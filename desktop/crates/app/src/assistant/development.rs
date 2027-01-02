//! The Development view: what `jarvis dev` adds to the card of the assistant. It
//! stands under the line to type in for as long as the preset is on. What
//! belongs to Development comes in here, in `development_view`.

use super::*;
use crate::words;
use jarvis_protocol::{DevelopmentInfo, FocusInfo, FocusPhase, FocusTimer};

/// The projects to choose from may be many; further ones are reached by turning.
const LONGEST_CHOICE: f32 = 132.0;

impl Assistant {
    /// `jarvis dev` was called. A core that is not there yet, or that ends before
    /// it has answered, is told when it has come.
    pub(super) fn develop(&mut self, folder: String) {
        self.wanted = Some(folder);
        if self.talk.runs() {
            self.ask_for_development();
        }
    }

    fn ask_for_development(&self) {
        if let Some(folder) = self.wanted.clone() {
            self.link.send(Command::EnterDevelopment { folder });
        }
    }

    pub(super) fn learn_development(&mut self, update: &Update) {
        match update {
            Update::Event(Event::Snapshot { .. }) => self.ask_for_development(),
            // Also when it could not be switched on, which is told beside it.
            Update::Event(Event::DevelopmentShown { .. }) => self.wanted = None,
            // The reason is shown; another `jarvis dev` tries again.
            Update::Refused(Command::EnterDevelopment { .. }, _) => self.wanted = None,
            _ => {}
        }
    }

    pub(super) fn development_view(
        &self,
        colors: &Colors,
        cx: &mut Context<Self>,
    ) -> Option<impl IntoElement + use<>> {
        let now = self.talk.development.as_ref()?;
        let language = self.talk.language;
        let project = if now.project.is_empty() {
            Word::NoProject.say(language)
        } else {
            now.project.as_str()
        };
        let title = format!("{} · {project}", Word::Development.say(language));
        let leave = Button::new("leave development")
            .ghost()
            .small()
            .label(Word::LeaveDevelopment.say(language))
            .on_click(cx.listener(|this, _, _, _| {
                this.link.send(Command::LeaveDevelopment {});
            }));
        let head = div()
            .flex()
            .items_center()
            .gap(dp(space::THINGS))
            .child(
                div()
                    .id("development")
                    .role(Role::Status)
                    .aria_label(title.clone())
                    .flex_1()
                    .min_w_0()
                    .font_weight(FontWeight::MEDIUM)
                    .line_clamp(2)
                    .child(title),
            )
            .child(leave);
        let choice = now.asks.then(|| self.project_choice(now, colors, cx));
        Some(
            div()
                .px(dp(space::EDGE))
                .py(dp(space::THINGS))
                .border_t_1()
                .border_color(colors.rule)
                .flex()
                .flex_col()
                .gap(dp(space::THINGS))
                .child(head)
                .children(choice)
                .children(self.focus_card(colors, cx))
                .child(self.microphone_line(now, colors, cx)),
        )
    }

    /// What the demo board shows of JARVIS, while there may be one.
    pub(super) fn board_now(&self) -> Option<board::Now> {
        let now = self.talk.development.as_ref()?;
        let language = self.talk.language;
        Some(board::Now {
            language,
            look: self.talk.look(),
            status: self.talk.status(),
            mic: words::of_mic(self.talk.mic)
                .say(language)
                .replace("{}", &now.keys),
            ready: self.talk.takes(),
        })
    }

    /// Where the person stopped, what is due, and the timer. What is known is
    /// told by the core; nothing here counts the time.
    fn focus_card(
        &self,
        colors: &Colors,
        cx: &mut Context<Self>,
    ) -> Option<impl IntoElement + use<>> {
        let focus = self.talk.focus.as_ref()?;
        let language = self.talk.language;
        let line = |text: &String| {
            div()
                .w_full()
                .text_size(dp(text::NOTE))
                .text_color(colors.soft)
                .line_clamp(3)
                .child(text.clone())
        };
        let timer = focus.timer.first();
        let about = match timer {
            Some(_) => vec![&focus.due],
            None => vec![&focus.last, &focus.stopped, &focus.due],
        };
        let about = about.into_iter().filter(|text| !text.is_empty());
        let action = self.talk.action.as_ref();
        let opened =
            action.filter(|(asked, ..)| !focus.shortcut.is_empty() && *asked == focus.shortcut);
        Some(
            div()
                .p(dp(space::PARTS))
                .rounded(dp(round::BOX))
                .bg(colors.rule.opacity(0.5))
                .flex()
                .flex_col()
                .gap(dp(space::THINGS))
                .children(timer.map(|timer| timer_view(timer, language, colors)))
                .children(about.map(line))
                .child(self.focus_buttons(focus, cx))
                .children(opened.map(|(_, status, text)| {
                    board::told(*status, text, language, colors).id("opened")
                })),
        )
    }

    fn focus_buttons(&self, focus: &FocusInfo, cx: &mut Context<Self>) -> Div {
        let language = self.talk.language;
        let minutes = focus.minutes;
        let turn = if focus.timer.is_empty() {
            let label = Word::StartFocus.say(language);
            Button::new("start focus")
                .primary()
                .small()
                .label(label.replace("{}", &minutes.to_string()))
                .on_click(cx.listener(move |this, _, _, _| this.start_focus(minutes)))
        } else {
            Button::new("cancel focus")
                .small()
                .label(Word::CancelFocus.say(language))
                .on_click(cx.listener(|this, _, _, _| this.cancel_focus()))
        };
        let open = (!focus.shortcut.is_empty()).then(|| {
            let label = Word::OpenIt.say(language).replace("{}", &focus.shortcut);
            Button::new("open shortcut")
                .small()
                .label(label)
                .on_click(cx.listener(|this, _, _, cx| this.open_shortcut(cx)))
        });
        let board = Button::new("demo board")
            .ghost()
            .small()
            .label(Word::DemoBoard.say(language))
            .on_click(cx.listener(|this, _, _, cx| this.open_board(cx)));
        actions().child(turn).children(open).child(board)
    }

    pub(super) fn start_focus(&mut self, minutes: i64) {
        self.link.send(Command::StartFocus { minutes });
    }

    pub(super) fn cancel_focus(&mut self) {
        self.link.send(Command::CancelFocus {});
    }

    pub(super) fn open_shortcut(&mut self, cx: &mut Context<Self>) {
        self.talk.action = None;
        self.link.send(Command::OpenShortcut {});
        cx.notify();
    }

    pub(super) fn open_board(&mut self, cx: &mut Context<Self>) {
        if let Some(now) = self.board_now() {
            self.desk.update(cx, |desk, cx| desk.open_board(now, cx));
        }
    }

    /// The folder belongs to none of the projects.
    fn project_choice(
        &self,
        now: &DevelopmentInfo,
        colors: &Colors,
        cx: &mut Context<Self>,
    ) -> impl IntoElement + use<> {
        let language = self.talk.language;
        let asked = if now.folder.is_empty() {
            Word::WhichProject.say(language).to_owned()
        } else {
            format!("{} {}", Word::UnknownFolder.say(language), now.folder)
        };
        let choose = |id: ElementId, label: String, name: String| {
            Button::new(id)
                .small()
                .label(label)
                .on_click(cx.listener(move |this, _, _, _| {
                    this.link
                        .send(Command::ChooseProject { name: name.clone() });
                }))
        };
        let mut buttons = Vec::new();
        for (number, name) in now.projects.iter().enumerate() {
            let id = ("development project", number).into();
            buttons.push(choose(id, name.clone(), name.clone()));
        }
        let without = Word::WithoutProject.say(language).to_owned();
        buttons.push(choose("no project".into(), without, String::new()));
        // There is nothing to choose from before one was named.
        let add = now.projects.is_empty().then(|| {
            Button::new("name projects")
                .ghost()
                .small()
                .label(Word::NameProjects.say(language))
                .on_click(cx.listener(|this, _, _, cx| {
                    this.desk
                        .update(cx, |desk, cx| desk.open_settings_at("general", cx));
                }))
        });
        div()
            .flex()
            .flex_col()
            .gap(dp(space::THINGS))
            .child(
                div()
                    .w_full()
                    .text_size(dp(text::NOTE))
                    .text_color(colors.soft)
                    .line_clamp(3)
                    .child(asked),
            )
            .child(
                div()
                    .id("development projects")
                    .max_h(dp(LONGEST_CHOICE))
                    .overflow_y_scroll()
                    .child(actions().children(buttons).children(add)),
            )
    }

    /// What becomes of the sound now, and push to talk. It says so where the
    /// input stays open although nothing is sent.
    fn microphone_line(
        &self,
        now: &DevelopmentInfo,
        colors: &Colors,
        cx: &mut Context<Self>,
    ) -> impl IntoElement + use<> {
        let language = self.talk.language;
        let told = words::of_mic(self.talk.mic)
            .say(language)
            .replace("{}", &now.keys);
        let (word, value) = if now.push_to_talk {
            (Word::TalkFreely, "off")
        } else {
            (Word::TalkWithKeys, "on")
        };
        let turn = Button::new("push to talk")
            .ghost()
            .small()
            .label(word.say(language).replace("{}", &now.keys))
            .on_click(cx.listener(move |this, _, _, _| {
                this.link.send(Command::ChangeSetting {
                    id: "push_to_talk".into(),
                    value: value.into(),
                });
            }));
        div()
            .flex()
            .flex_wrap()
            .items_center()
            .gap(dp(space::THINGS))
            .child(
                div()
                    .id("microphone use")
                    .role(Role::Status)
                    .aria_label(told.clone())
                    .w_full()
                    .text_size(dp(text::NOTE))
                    .text_color(colors.soft)
                    .child(told),
            )
            .child(turn)
    }
}

fn timer_view(timer: &FocusTimer, language: Language, colors: &Colors) -> impl IntoElement + use<> {
    let phase = match timer.phase {
        FocusPhase::Focus => Word::Focus,
        FocusPhase::Break => Word::Break,
    };
    let phase = phase.say(language);
    let title = if timer.title.is_empty() {
        phase.to_owned()
    } else {
        format!("{phase} · {}", timer.title)
    };
    let share = (timer.share / 100.0).clamp(0.0, 1.0) as f32;
    div()
        .id("focus")
        .role(Role::Status)
        .aria_label(format!("{title}. {}", timer.told))
        .flex()
        .flex_col()
        .gap(dp(space::THINGS))
        .child(
            div()
                .font_weight(FontWeight::MEDIUM)
                .line_clamp(2)
                .child(title),
        )
        .child(timer.told.clone())
        .child(
            div()
                .h(dp(4.0))
                .w_full()
                .rounded_full()
                .bg(colors.rule)
                .child(
                    div()
                        .h_full()
                        .w(relative(share))
                        .rounded_full()
                        .bg(colors.live),
                ),
        )
}
