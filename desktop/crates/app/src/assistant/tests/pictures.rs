//! Pictures of every state, to look at. See docs/plans/run/pictures/README.md.

use std::path::Path;
use std::sync::Arc;

use gpui_kit::platform::{current_headless_renderer, current_platform};
use gpui_kit::{AnyWindowHandle, HeadlessAppContext, RenderImage};
use image::{Frame, RgbaImage};

use super::windows::{self, LANGUAGES, Way, paper};
use super::*;

/// More pixels than on an ordinary screen, so that details can be seen.
const SHARP: f32 = 2.0;

/// The states of the core and of the window, in the order of the sheet.
const STATES: [&str; 9] = [
    "Listening",
    "Thinking",
    "Speaking",
    "Sleeping",
    "Locked",
    "Muted",
    "Stopped",
    "Question",
    "Copied text",
];

fn context() -> HeadlessAppContext {
    let text = current_platform(true).text_system();
    HeadlessAppContext::with_platform(text, Arc::new(crate::Icons), current_headless_renderer)
}

fn photograph(cx: &mut HeadlessAppContext, window: AnyWindowHandle) -> RgbaImage {
    cx.simulate_window_scale_factor_change(window, SHARP);
    cx.run_until_parked();
    cx.capture_screenshot(window).unwrap()
}

/// The window, or the ball it folds into. None where a state has no ball.
fn picture(state: &str, theme: Theme, low: bool, folded: bool) -> Option<RgbaImage> {
    let mut cx = context();
    cx.update(gpui_kit::init);
    let (link, _sent) = Link::unconnected();
    let (tell, updates) = async_channel::unbounded();
    let mut view = None;
    let window = cx
        .open_window(first_size(), |window, cx| {
            let places = SharedPlaces::default();
            let assistant =
                cx.new(|cx| Assistant::new(link, updates, None, places, |_| {}, window, cx));
            view = Some(assistant.clone());
            cx.new(|cx| gpui_kit::base::Root::new(assistant, window, cx).bg(paper(theme)))
        })
        .unwrap();
    let mut look = crate::look::tests::plain();
    (look.theme, look.low) = (theme, low);
    let known = Event::Snapshot {
        name: "JARVIS".into(),
        language: "en".into(),
        state: State::Listening,
        muted: false,
        configured: true,
        chat_id: "a".into(),
        lines: vec![],
        chats: vec![],
        look,
    };
    tell.try_send(Update::Event(known)).unwrap();
    let core = |state| Some(Update::Event(Event::StateChanged { state }));
    let update = match state {
        "Listening" => core(State::Listening),
        "Thinking" => core(State::Thinking),
        "Speaking" => core(State::Speaking),
        "Sleeping" => core(State::Sleeping),
        "Locked" => core(State::Locked),
        "Muted" => Some(Update::Event(Event::MutedChanged { muted: true })),
        "Stopped" => Some(Update::Stopped(crate::link::Reason::Failed)),
        "Question" => Some(Update::Event(question())),
        _ => None,
    };
    if let Some(update) = update {
        tell.try_send(update).unwrap();
    }
    cx.run_until_parked();
    let view = view.unwrap();
    // A question opens the window, and the buttons for a text have no ball.
    if folded && matches!(state, "Question" | "Copied text") {
        return None;
    }
    if state == "Copied text" {
        let copied = view.read_with(&cx, |view, _| view.copied.clone());
        let text = "please fix this sentence".to_owned();
        copied.update(&mut cx, |copied, cx| copied.take(text, (50, 50), cx));
        cx.run_until_parked();
        let all = cx.update(|cx| cx.windows());
        let buttons = all.into_iter().find(|one| *one != window.into()).unwrap();
        let root = buttons.downcast::<gpui_kit::base::Root>().unwrap();
        root.update(&mut cx, |root, _, cx| {
            root.style().background = Some(paper(theme).into());
            cx.notify();
        })
        .unwrap();
        return Some(photograph(&mut cx, buttons));
    }
    window
        .update(&mut cx, |_, window, cx| {
            view.update(cx, |view, cx| {
                if folded {
                    view.fold(window, cx);
                }
                // As it is after two seconds with a voice.
                for _ in 0..60 {
                    view.orb.hear(0.7);
                    view.orb.advance(0.033, view.still());
                }
                view.painted = None;
                cx.notify();
            });
        })
        .unwrap();
    Some(photograph(&mut cx, window.into()))
}

/// All of them beside each other, with their names.
struct Sheet {
    theme: Theme,
    rows: Vec<(&'static str, Vec<Option<RgbaImage>>)>,
}

impl Render for Sheet {
    fn render(&mut self, _: &mut Window, _: &mut Context<Self>) -> impl IntoElement {
        let ink = if self.theme == Theme::Dark {
            0xf2f2f0
        } else {
            0x1a1a19
        };
        let wide = |column: usize| px([500.0, 170.0][column % 2]);
        let names = ["Normal", "folded", "Low-resource", "folded"];
        let head = names.into_iter().enumerate();
        let head = head.map(|(column, name)| div().w(wide(column)).child(name));
        let rows = self.rows.iter().map(|(state, pictures)| {
            let cells = pictures.iter().enumerate().map(|(column, picture)| {
                let cell = div().w(wide(column)).flex().justify_center();
                cell.children(picture.as_ref().map(|picture| {
                    let side = |pixels: u32| px(pixels as f32 / SHARP);
                    let (width, height) = (side(picture.width()), side(picture.height()));
                    img(shown(picture)).w(width).h(height)
                }))
            });
            div()
                .flex()
                .items_center()
                .child(div().w(px(110.0)).child(*state))
                .children(cells)
        });
        div()
            .size_full()
            .flex()
            .flex_col()
            .p(px(20.0))
            .gap(px(6.0))
            .bg(paper(self.theme))
            .text_color(gpui_kit::rgb(ink))
            .text_size(px(16.0))
            .child(div().flex().pl(px(110.0)).children(head))
            .children(rows)
    }
}

/// The toolkit wants blue first.
fn shown(picture: &RgbaImage) -> Arc<RenderImage> {
    let mut picture = picture.clone();
    for pixel in picture.pixels_mut() {
        pixel.0.swap(0, 2);
    }
    Arc::new(RenderImage::new([Frame::new(picture)]))
}

fn sheet(theme: Theme) -> RgbaImage {
    let rows: Vec<_> = STATES
        .into_iter()
        .map(|state| {
            let kinds = [(false, false), (false, true), (true, false), (true, true)];
            let one = |(low, folded)| picture(state, theme, low, folded);
            (state, kinds.map(one).to_vec())
        })
        .collect();
    let tallest = |row: &[Option<RgbaImage>]| {
        let all = row.iter().flatten().map(RgbaImage::height);
        all.max().unwrap_or(0) as f32 / SHARP
    };
    let high: f32 = rows.iter().map(|(_, row)| tallest(row) + 6.0).sum();
    let mut cx = context();
    cx.update(gpui_kit::init);
    let sheet = Sheet { theme, rows };
    let window = cx
        .open_window(size(px(1490.0), px(high + 70.0)), |_, cx| cx.new(|_| sheet))
        .unwrap();
    photograph(&mut cx, window.into())
}

/// `STATE_PICTURES=folder cargo test pictures_of_every_state -- --ignored`
#[test]
#[ignore = "pictures to look at; they need a graphics driver"]
fn pictures_of_every_state() {
    let Some(folder) = std::env::var_os("STATE_PICTURES") else {
        return;
    };
    for (name, theme) in [("dark", Theme::Dark), ("light", Theme::Light)] {
        let file = Path::new(&folder).join(format!("states-{name}.png"));
        sheet(theme).save(file).unwrap();
    }
}

/// One file for each window, look and language; `design/look_sheet.py` puts
/// them on the sheet. `WINDOW_PICTURES=folder cargo test pictures_of_every_window
/// -- --ignored`. `WINDOW_NAMES=card` draws only those that begin so.
#[test]
#[ignore = "pictures to look at; they need a graphics driver"]
fn pictures_of_every_window() {
    let Some(folder) = std::env::var_os("WINDOW_PICTURES") else {
        return;
    };
    let looks = [
        ("dark", Theme::Dark, false),
        ("light", Theme::Light, false),
        ("low", Theme::Dark, true),
    ];
    std::thread::scope(|all| {
        for (look, theme, low) in looks {
            for language in LANGUAGES {
                let folder = Path::new(&folder).join(format!("{look}-{language}"));
                std::fs::create_dir_all(&folder).unwrap();
                all.spawn(move || {
                    let way = Way {
                        language,
                        theme,
                        accent: Accent::Cyan,
                        low,
                        scale: 100,
                    };
                    let only = std::env::var("WINDOW_NAMES").unwrap_or_default();
                    for name in windows::all() {
                        if !name.starts_with(&only) {
                            continue;
                        }
                        let mut shown = windows::open(&name, way, current_headless_renderer);
                        let picture = shown.cx.capture_screenshot(shown.window).unwrap();
                        picture.save(folder.join(format!("{name}.png"))).unwrap();
                    }
                });
            }
        }
    });
}
