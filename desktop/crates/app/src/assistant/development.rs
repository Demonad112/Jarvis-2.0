//! The Development view: what `jarvis dev` adds to the card of the assistant. It
//! stands under the line to type in for as long as the preset is on. What
//! belongs to Development comes in here, in `development_view`.

use super::*;
use crate::words;
use jarvis_protocol::DevelopmentInfo;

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
                .child(self.microphone_line(now, colors, cx)),
        )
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
