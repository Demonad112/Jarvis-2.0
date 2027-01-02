//! Every window of JARVIS with what the core would show in it, in three
//! languages: `windows.json` is made by `design/look_data.py`. For the checks of
//! the look (look.rs) and for its pictures (pictures.rs).

use std::collections::BTreeMap;
use std::sync::{Arc, OnceLock};

use gpui_kit::{AnyWindowHandle, HeadlessAppContext, PlatformHeadlessRenderer, PlatformTextSystem};

use super::*;

pub const LANGUAGES: [&str; 3] = ["en", "ru", "uz"];

/// Where nothing shines through: what the floating windows stand on.
pub fn paper(theme: Theme) -> Hsla {
    let color = if theme == Theme::Dark {
        0x3a3f47
    } else {
        0xc9ced6
    };
    gpui_kit::rgb(color).into()
}

/// How a window is to be shown.
#[derive(Debug, Clone, Copy)]
pub struct Way {
    pub language: &'static str,
    pub theme: Theme,
    pub accent: Accent,
    pub low: bool,
    pub scale: i64,
}

/// The pages of the settings, as `jarvis_core/settings.py` names them.
const PAGES: [&str; 9] = [
    "general",
    "assistant",
    "models",
    "voice",
    "control",
    "schedules",
    "memory",
    "plugins",
    "about",
];
const STEPS: [&str; 6] = ["model", "key", "system", "terms", "language", "rights"];
const TOUR: usize = 8;

/// The names of all windows, and of what they can show.
pub fn all() -> Vec<String> {
    let mut names: Vec<String> = [
        "line",
        "more",
        "answer",
        "problem",
        "version",
        "ball",
        "question delete",
        "question hands",
        "card plan",
        "card meeting",
        "card evening",
        "card due",
        "card fact",
        "card work",
        "ball card plan",
        "copied",
        "panel weather",
        "panel system",
        "panel battery",
        "text",
        "list items",
        "list meter",
        "lesson",
        "development choose",
        "development empty",
        "development start",
        "development running",
        "development opened",
        "board nothing",
        "board done",
        "board unverified",
        "board failed",
        "board pending",
        "board blocked",
    ]
    .map(String::from)
    .into();
    names.extend(PAGES.map(|page| format!("settings {page}")));
    names.extend(STEPS.map(|step| format!("setup {step}")));
    names.extend((0..TOUR).map(|page| format!("tour {page}")));
    names
}

pub type Told = BTreeMap<String, serde_json::Value>;

/// What the core tells in this language.
pub fn told(language: &str) -> &'static Told {
    static ALL: OnceLock<BTreeMap<String, Told>> = OnceLock::new();
    let read = || serde_json::from_str(include_str!("windows.json")).expect("see look_data.py");
    &ALL.get_or_init(read)[language]
}

/// What turns a window into a picture, or into something else.
pub type Draws = fn() -> gpui_kit::Result<Option<Box<dyn PlatformHeadlessRenderer>>>;

/// The letters of this system. macOS gives its whole platform only to the main
/// thread, where no test runs, so there it is asked for its letters alone.
pub fn system_text() -> Arc<dyn PlatformTextSystem> {
    #[cfg(target_os = "macos")]
    return Arc::new(gpui_platform_apple::AppleTextSystem::new());
    #[cfg(not(target_os = "macos"))]
    gpui_kit::platform::current_platform(true).text_system()
}

fn context(draws: Draws) -> HeadlessAppContext {
    thread_local! {
        /// Finding the fonts of the system takes longer than a window.
        static TEXT: Arc<dyn PlatformTextSystem> = system_text();
    }
    let text = TEXT.with(Arc::clone);
    HeadlessAppContext::with_platform(text, Arc::new(crate::Icons), draws)
}

/// One window, filled. The context has to outlive it.
pub struct Filled {
    pub cx: HeadlessAppContext,
    pub window: AnyWindowHandle,
}

pub fn open(name: &str, way: Way, draws: Draws) -> Filled {
    let mut cx = context(draws);
    cx.update(gpui_kit::init);
    let told = told(way.language);
    let event = |name: &str| -> Update {
        let known = told.get(name).unwrap_or_else(|| panic!("no {name}"));
        Update::Event(serde_json::from_value(known.clone()).expect(name))
    };
    let word = |name: &str| told["words"][name].as_str().unwrap().to_owned();
    let (link, _sent) = Link::unconnected();
    let (tell, updates) = async_channel::unbounded();
    let mut view = None;
    let main = cx
        .open_window(first_size(), |window, cx| {
            let places = SharedPlaces::default();
            let assistant =
                cx.new(|cx| Assistant::new(link, updates, None, places, |_| {}, window, cx));
            view = Some(assistant.clone());
            cx.new(|cx| gpui_kit::base::Root::new(assistant, window, cx).bg(paper(way.theme)))
        })
        .unwrap();
    let view = view.unwrap();
    let mut look = crate::look::tests::plain();
    (look.theme, look.accent) = (way.theme, way.accent);
    (look.low, look.scale) = (way.low, way.scale);
    let (kind, rest) = name.split_once(' ').unwrap_or((name, ""));
    let happen = |update: Update| {
        tell.try_send(update).unwrap();
        cx.run_until_parked();
    };
    happen(Update::Event(Event::Snapshot {
        name: "JARVIS".into(),
        language: way.language.into(),
        state: State::Listening,
        muted: false,
        configured: kind != "setup",
        chat_id: "a".into(),
        lines: vec![],
        chats: vec![],
        look,
    }));
    let said = |role, text: String| {
        let line = Line { role, text };
        Update::Event(Event::Said {
            chat_id: "a".into(),
            line,
        })
    };
    match kind {
        "answer" => {
            happen(said(Speaker::You, word("heard")));
            happen(said(Speaker::Assistant, word("answer")));
        }
        "problem" => happen(Update::Stopped(crate::link::Reason::Failed)),
        "version" => happen(Update::Version(News::Ready("2.0.10".into()))),
        "question" | "card" | "panel" | "text" | "lesson" | "setup" => {
            happen(event(if kind == "setup" { kind } else { name }));
        }
        "development" | "board" => {
            let choose = rest == "choose";
            happen(event(if choose { name } else { "development on" }));
            let mic = jarvis_protocol::Mic::Waiting;
            happen(Update::Event(Event::MicrophoneShown { mic }));
            happen(event(match rest {
                "empty" | "choose" => "focus empty",
                "running" => "focus running",
                _ => "focus start",
            }));
            if rest == "opened" {
                happen(event("action opened"));
            }
        }
        "ball" if !rest.is_empty() => happen(event(rest)),
        "list" => {
            let page = match rest {
                "items" => jarvis_protocol::RecordPage::Items,
                _ => jarvis_protocol::RecordPage::Meter,
            };
            happen(Update::Event(Event::RecordsAsked { page }));
            happen(event(name));
        }
        "settings" => {
            happen(Update::Event(Event::SettingsAsked {}));
            happen(event("settings"));
        }
        "tour" => happen(Update::Event(Event::WindowsAsked {
            act: WindowsAct::Tour,
        })),
        _ => {}
    }
    let desk = view.read_with(&cx, |view, _| view.desk.clone());
    let own = |cx: &mut HeadlessAppContext, act: &mut dyn FnMut(&mut Window, &mut App)| {
        let all = cx.update(|cx| cx.windows());
        let other = all.into_iter().find(|one| *one != main.into());
        let other = other.expect("it has a window of its own");
        other.update(cx, |_, window, cx| act(window, cx)).unwrap();
        cx.run_until_parked();
    };
    match kind {
        "more" => view.update(&mut cx, |view, cx| {
            view.more = true;
            cx.notify();
        }),
        "ball" => main
            .update(&mut cx, |_, window, cx| {
                view.update(cx, |view, cx| view.fold(window, cx));
            })
            .unwrap(),
        "board" => {
            view.update(&mut cx, |view, cx| view.open_board(cx));
            cx.run_until_parked();
            if rest != "nothing" {
                tell.try_send(event(&format!("action {rest}"))).unwrap();
            }
        }
        "copied" => {
            let copied = view.read_with(&cx, |view, _| view.copied.clone());
            let text = word("copied");
            copied.update(&mut cx, |copied, cx| copied.take(text, (50, 50), cx));
        }
        "settings" => {
            let page = PAGES.into_iter().find(|page| *page == rest).unwrap();
            let settings = desk.read_with(&cx, |desk, _| desk.settings()).unwrap();
            settings.update(&mut cx, |settings, cx| settings.go_to(page, cx));
        }
        "tour" => {
            let tour = desk.read_with(&cx, |desk, _| desk.tour()).unwrap();
            for _ in 0..rest.parse().unwrap() {
                tour.update(&mut cx, |tour, cx| tour.turn_on(cx));
            }
        }
        "setup" => {
            let first = desk.read_with(&cx, |desk, _| desk.first()).unwrap();
            let steps = STEPS.into_iter().position(|step| step == rest).unwrap();
            for step in 0..steps {
                own(&mut cx, &mut |window, cx| {
                    first.update(cx, |first, cx| match step {
                        0 => first.choose(0, window, cx),
                        1 => {
                            first.check(cx);
                            first.told(
                                crate::first::Answer {
                                    ok: true,
                                    text: String::new(),
                                    models: vec!["gemini-live".into()],
                                    name: "gemini-live".into(),
                                    warning: String::new(),
                                },
                                cx,
                            );
                        }
                        3 => first.agree(true, true),
                        _ => {}
                    });
                    first.update(cx, |first, cx| {
                        first.on(window, cx);
                    });
                });
            }
        }
        _ => {}
    }
    if name == "setup terms" {
        // Before that one cannot go on, and "Next" is pale on purpose.
        let first = desk.read_with(&cx, |desk, _| desk.first()).unwrap();
        first.update(&mut cx, |first, _| first.agree(true, true));
    }
    cx.run_until_parked();
    let windows = cx.update(|cx| cx.windows());
    let other = windows.into_iter().find(|one| *one != main.into());
    let window = other.unwrap_or(main.into());
    if let Some(root) = window.downcast::<gpui_kit::base::Root>() {
        let shown = root.update(&mut cx, |root, _, cx| {
            root.style().background = Some(paper(way.theme).into());
            cx.notify();
        });
        shown.unwrap();
    }
    // It takes the size of what is in it when it is drawn again.
    for _ in 0..3 {
        cx.simulate_window_scale_factor_change(window, 2.0);
        cx.update_window(window, |_, window, _| window.refresh())
            .unwrap();
        cx.run_until_parked();
        if matches!(kind, "setup" | "tour") && !way.low {
            // What is in them comes in slowly.
            cx.advance_clock(Duration::from_secs(1));
        }
    }
    Filled { cx, window }
}
