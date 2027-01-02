//! The demo board: the orb, the microphone, and one real action on this
//! computer with what came of it. It is opened by hand from the Development
//! view. Only here the orb moves while that preset keeps everything else still,
//! and all of it ends with the window.

use std::time::{Duration, Instant};

use gpui_kit::component::button::Button;
use gpui_kit::component::{Icon, Sizable};
use gpui_kit::prelude::*;
use gpui_kit::*;
use jarvis_protocol::{ActionStatus, Command, Event, Role as Speaker};

use crate::assistant::Escape;
use crate::desk::Desk;
use crate::link::{Link, Update};
use crate::look::{self, Colors, dp, round, space, text};
use crate::orb::{self, Look, Orb};
use crate::platform::{self, Hold};
use crate::style::{
    MoveWindow, Placed, Placement, SharedPlaces, card, edges, follow_theme, margin, pin, screen,
    tool, width_on,
};
use crate::words::{self, Language, Word};

const WIDTH: f32 = 380.0;
const ORB: f32 = 148.0;
const FRAME: Duration = Duration::from_millis(33);
/// What can be tried. The words are a local command (core/instant_commands.py),
/// said like any other: into the chat, through the gateway, with its questions.
const VOLUMES: [(u8, &str); 2] = [(30, "volume 30"), (50, "volume 50")];

pub fn first_size() -> Size<Pixels> {
    size(dp(WIDTH) + margin() * 2.0, dp(460.0))
}

/// Said by the board: when it is not taken, the board tells, and it is not put
/// into the line to type in. What is typed there always names its chat.
pub fn is_its_own(command: &Command) -> bool {
    matches!(command, Command::Send { text, chat_id: None }
        if VOLUMES.iter().any(|(_, words)| words == text))
}

/// What the assistant knows, as far as it is shown here.
#[derive(Debug, Clone, PartialEq)]
pub struct Now {
    pub language: Language,
    pub look: Look,
    pub status: Word,
    pub mic: String,
    /// The core takes requests.
    pub ready: bool,
}

/// What came of the last action.
#[derive(Debug, Clone, PartialEq)]
pub enum Outcome {
    Nothing,
    /// Nothing was heard of it yet.
    Asked(String),
    Told {
        asked: String,
        status: ActionStatus,
        text: String,
    },
}

pub struct Board {
    now: Now,
    pub outcome: Outcome,
    orb: Orb,
    painted: Option<orb::Painted>,
    drawn: Option<Instant>,
    pub frame: Option<Task<()>>,
    /// The person asked the system for no movement.
    pub still: bool,
    /// The window is on its way out.
    over: bool,
    link: Link,
    desk: WeakEntity<Desk>,
    placement: Placement,
    focus: FocusHandle,
    pub window: AnyWindowHandle,
    _subscriptions: Vec<Subscription>,
}

impl Board {
    pub fn new(
        now: Now,
        link: Link,
        desk: WeakEntity<Desk>,
        places: SharedPlaces,
        window: &mut Window,
        cx: &mut Context<Self>,
    ) -> Board {
        follow_theme(window, cx);
        let mut placement = Placement::new("board", Hold::Corner, places);
        placement.come_out(window);
        let subscriptions = vec![
            cx.observe_window_appearance(window, |_, window, cx| {
                follow_theme(window, cx);
                cx.notify();
            }),
            cx.observe_window_activation(window, |this, window, cx| {
                this.placement.keep_glass(window, cx);
            }),
            cx.observe_window_bounds(window, |this, window, cx| {
                this.placement.moved(window, cx);
            }),
        ];
        let focus = cx.focus_handle();
        focus.focus(window, cx);
        let this = cx.weak_entity();
        window.on_window_should_close(cx, move |_, cx| {
            let _ = this.update(cx, |this, cx| this.leave(cx));
            true
        });
        let mut orb = Orb::new();
        orb.show(now.look);
        Board {
            now,
            outcome: Outcome::Nothing,
            orb,
            painted: None,
            drawn: None,
            frame: None,
            still: platform::wants_stillness(),
            over: false,
            link,
            desk,
            placement,
            focus,
            window: window.window_handle(),
            _subscriptions: subscriptions,
        }
    }

    pub fn show(&mut self, now: Now, cx: &mut Context<Self>) {
        if self.now != now {
            self.orb.show(now.look);
            self.now = now;
            cx.notify();
        }
    }

    pub fn hear(&mut self, level: f32, cx: &mut Context<Self>) {
        if self.still || self.over {
            return;
        }
        let rested = !self.orb.moves();
        self.orb.hear(level);
        // While it moves, the next picture is already on its way.
        if rested && self.orb.moves() {
            cx.notify();
        }
    }

    /// Any local action is shown, also one that was typed or said.
    pub fn learn(&mut self, update: &Update, cx: &mut Context<Self>) {
        let lost = Word::BoardLost.say(self.now.language);
        let told = |asked: &str, status, text: &str| Outcome::Told {
            asked: asked.to_owned(),
            status,
            text: text.to_owned(),
        };
        let outcome = match (update, &self.outcome) {
            (
                Update::Event(Event::ActionTold {
                    asked,
                    status,
                    text,
                }),
                _,
            ) => told(asked, *status, text),
            // Answered without a receipt: local commands are switched off, and
            // the model has taken it. What it says was not checked here.
            (Update::Event(Event::Said { line, .. }), Outcome::Asked(asked))
                if line.role == Speaker::Assistant =>
            {
                told(asked, ActionStatus::Unverified, &line.text)
            }
            (Update::Refused(command, problem), Outcome::Asked(asked)) if is_its_own(command) => {
                told(asked, ActionStatus::Blocked, &problem.message)
            }
            (Update::Unsent(command), Outcome::Asked(asked)) if is_its_own(command) => {
                told(asked, ActionStatus::Unverified, lost)
            }
            (
                Update::Stopped(_),
                Outcome::Asked(asked)
                | Outcome::Told {
                    asked,
                    status: ActionStatus::Pending | ActionStatus::Started,
                    ..
                },
            ) => told(asked, ActionStatus::Unverified, lost),
            _ => return,
        };
        self.outcome = outcome;
        cx.notify();
    }

    fn busy(&self) -> bool {
        matches!(
            self.outcome,
            Outcome::Asked(_)
                | Outcome::Told {
                    status: ActionStatus::Pending,
                    ..
                }
        )
    }

    pub fn attempt(&mut self, number: usize, cx: &mut Context<Self>) {
        if !self.now.ready || self.busy() {
            return;
        }
        let text = VOLUMES[number].1.to_owned();
        self.outcome = Outcome::Asked(text.clone());
        self.link.send(Command::Send {
            text,
            chat_id: None,
        });
        cx.notify();
    }

    /// To a free place, in front. All of them `make_room` before.
    pub fn settle(&mut self, cx: &mut Context<Self>) {
        self.placement.settle();
        cx.notify();
    }

    pub fn make_room(&self) {
        self.placement.leave();
    }

    pub fn raise(&self, window: &Window, cx: &App) {
        self.placement.raise(window, cx);
    }

    fn leave(&mut self, cx: &mut Context<Self>) {
        self.rest();
        let _ = self.desk.update(cx, |desk, cx| desk.board_closed(cx));
    }

    /// Nothing moves or is listened to from now on.
    fn rest(&mut self) {
        self.over = true;
        self.frame = None;
    }

    pub fn close(&mut self, window: &mut Window, cx: &mut Context<Self>) {
        self.leave(cx);
        self.go_back(window, cx);
    }

    pub fn go_back(&mut self, window: &mut Window, cx: &mut Context<Self>) {
        self.rest();
        self.placement.go_back(window, cx);
    }

    fn orb_view(
        &mut self,
        color: Hsla,
        window: &mut Window,
        cx: &mut Context<Self>,
    ) -> impl IntoElement + use<> {
        let now = Instant::now();
        // After a rest the time in between did not pass for the orb.
        let passed = self
            .drawn
            .map_or(0.0, |before| (now - before).as_secs_f32().min(0.05));
        let still = self.still || self.over;
        self.orb.mark(look::now().low);
        let before = !still && self.orb.moves();
        self.orb.advance(passed, still);
        let moving = !still && self.orb.moves();
        self.drawn = moving.then_some(now);
        if !moving {
            self.frame = None;
        } else if self.frame.is_none() {
            self.frame = Some(cx.spawn(async move |this, cx| {
                cx.background_executor().timer(FRAME).await;
                let _ = this.update(cx, |this, cx| {
                    this.frame = None;
                    cx.notify();
                });
            }));
        }
        let points = (f32::from(dp(ORB)) * window.scale_factor()).round() as usize;
        let shows = self.orb.shows();
        let wanted = (points, color, shows);
        let known = self.painted.as_ref();
        if before || known.is_none_or(|(_, side, shade, look)| (*side, *shade, *look) != wanted) {
            let picture = self.orb.picture(points, color);
            if let Some((old, ..)) = self.painted.replace((picture, points, color, shows)) {
                let _ = window.drop_image(old);
            }
        }
        let picture = self.painted.as_ref().map(|(picture, ..)| picture.clone());
        div()
            .size(dp(ORB))
            .children(picture.map(|picture| img(picture).size_full()))
    }

    fn header(&self, cx: &mut Context<Self>) -> impl IntoElement + use<> {
        let language = self.now.language;
        div()
            .id("header")
            .flex()
            .items_center()
            .gap_1()
            .pl(dp(20.0))
            .pr(dp(10.0))
            .pt(dp(10.0))
            .moves_window()
            .child(
                div()
                    .flex_1()
                    .min_w_0()
                    .font_weight(FontWeight::SEMIBOLD)
                    .child(Word::DemoBoard.say(language)),
            )
            .child(pin(self.placement.above(), language, cx))
            .child(
                tool("close", "icons/close.svg", Word::Close.say(language))
                    .on_click(cx.listener(|this, _, window, cx| this.close(window, cx))),
            )
    }

    fn outcome_view(&self, colors: &Colors) -> impl IntoElement + use<> {
        let language = self.now.language;
        let soft = |text: String| {
            div()
                .text_size(dp(text::NOTE))
                .text_color(colors.soft)
                .child(text)
        };
        let (asked, result) = match &self.outcome {
            Outcome::Nothing => (
                None,
                soft(Word::BoardNothing.say(language).to_owned()).into_any_element(),
            ),
            Outcome::Asked(asked) => (
                Some(asked),
                soft(Word::Wait.say(language).to_owned()).into_any_element(),
            ),
            Outcome::Told {
                asked,
                status,
                text,
            } => (
                Some(asked),
                told(*status, text, language, colors).into_any_element(),
            ),
        };
        let asked = asked.map(|words| {
            let label = Word::BoardAsked.say(language);
            soft(format!("{label}: {words}")).line_clamp(2)
        });
        div()
            .p(dp(space::PARTS))
            .rounded(dp(round::BOX))
            .bg(colors.rule.opacity(0.5))
            .flex()
            .flex_col()
            .gap(dp(space::THINGS))
            .children(asked)
            .child(result)
    }
}

/// The status in words and with a sign of its own, for a colour alone would not
/// tell everyone, and under it what was found.
pub fn told(status: ActionStatus, text: &str, language: Language, colors: &Colors) -> Div {
    let (icon, color) = match status {
        ActionStatus::Done => ("icons/check.svg", colors.live),
        ActionStatus::Unverified => ("icons/circle-question-mark.svg", colors.warn),
        ActionStatus::Failed => ("icons/octagon-x.svg", colors.bad),
        ActionStatus::Blocked => ("icons/lock.svg", colors.bad),
        ActionStatus::Pending | ActionStatus::Started => ("icons/clock.svg", colors.soft),
    };
    let word = words::of_action(status).say(language);
    div()
        .w_full()
        .flex()
        .flex_col()
        .gap(dp(2.0))
        .child(
            div()
                .flex()
                .items_center()
                .gap(dp(6.0))
                .font_weight(FontWeight::MEDIUM)
                .child(Icon::empty().path(icon).size(dp(16.0)).text_color(color))
                .child(div().flex_1().min_w_0().child(word)),
        )
        .child(
            div()
                .w_full()
                .text_size(dp(text::NOTE))
                .line_clamp(4)
                .child(text.to_owned()),
        )
}

impl Placed for Board {
    fn placement(&mut self) -> &mut Placement {
        &mut self.placement
    }
}

impl Render for Board {
    fn render(&mut self, window: &mut Window, cx: &mut Context<Self>) -> impl IntoElement {
        let colors = Colors::of(window);
        let this = cx.weak_entity();
        let screen = screen(window, cx);
        let chosen = self.placement.chosen();
        let most = screen.width - margin() * 2.0;
        let width = chosen.map_or(width_on(screen, WIDTH), |(width, _)| width.min(most));
        let language = self.now.language;
        let orb = self.orb_view(colors.live, window, cx);
        // Gone while a press could do nothing. Not for the moment in which the
        // core answers, or they would flicker.
        let waits = self.busy() && !matches!(self.outcome, Outcome::Asked(_));
        let offered = self.now.ready && !waits;
        let buttons = VOLUMES.iter().enumerate().map(|(number, (percent, _))| {
            let label = Word::BoardVolume.say(language);
            Button::new(("volume", number))
                .small()
                .label(label.replace("{}", &percent.to_string()))
                .on_click(cx.listener(move |this, _, _, cx| this.attempt(number, cx)))
        });
        let buttons = div()
            .flex()
            .flex_wrap()
            .gap(dp(space::THINGS))
            .children(buttons);
        let small = |text: String| {
            div()
                .w_full()
                .text_size(dp(text::NOTE))
                .text_color(colors.soft)
                .child(text)
        };
        let status = self.now.status.say(language);
        let card = card(&colors)
            .relative()
            .flex()
            .flex_col()
            .w(width)
            .child(self.header(cx))
            .child(
                div()
                    .px(dp(20.0))
                    .pt(dp(6.0))
                    .pb(dp(16.0))
                    .flex()
                    .flex_col()
                    .gap(dp(12.0))
                    .child(
                        div()
                            .id("state")
                            .role(Role::Status)
                            .aria_label(format!("{status}. {}", self.now.mic))
                            .flex()
                            .flex_col()
                            .items_center()
                            .gap(dp(4.0))
                            .child(orb)
                            .child(div().font_weight(FontWeight::MEDIUM).child(status))
                            .child(small(self.now.mic.clone()).text_center()),
                    )
                    .child(small(Word::BoardTold.say(language).to_owned()))
                    .children(offered.then_some(buttons))
                    .child(self.outcome_view(&colors)),
            )
            .child(edges(false, &colors, cx));
        div()
            .key_context("Board")
            .track_focus(&self.focus)
            .on_action(cx.listener(|this, _: &Escape, window, cx| this.close(window, cx)))
            .size_full()
            .flex()
            .flex_col()
            .items_center()
            .pt(margin())
            .text_size(dp(text::BODY))
            .text_color(colors.ink)
            .on_children_prepainted(move |cards, window, cx| {
                if let Some(&card) = cards.first() {
                    let room = margin() * 2.0;
                    let wanted = size(width + room, (card.size.height + room).ceil());
                    let _ = this.update(cx, |this, cx| this.placement.fit(wanted, window, cx));
                }
            })
            .child(card.flex_shrink_0())
    }
}
