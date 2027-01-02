//! What the window knows. No drawing here, so it can be tested on its own.

use jarvis_protocol::{
    ActionStatus, CardInfo, Command, Danger, DevelopmentInfo, ErrorCode, Event, FocusInfo, Mic,
    Role, Severity, State,
};

use crate::link::{Reason, Update};
use crate::orb::Look;
use crate::words::{self, Language, Word};

#[derive(Debug, Clone, Copy, PartialEq, Eq)]
enum Core {
    Starting,
    Running(State),
    Stopped(Reason),
}

/// The one thing shown under the input.
#[derive(Debug, Clone, PartialEq)]
pub enum Body {
    Answer(String),
    /// The answer so far; the finished line takes its place.
    Writing(String),
    Problem(String),
    /// Fixed text, and what it is about.
    Told(Word, String),
}

/// An action that waits for the person.
#[derive(Debug, Clone, PartialEq)]
pub struct Question {
    id: String,
    nonce: String,
    pub title: String,
    pub detail: String,
    pub warning: Option<Word>,
    /// What may be allowed for longer, if anything.
    pub trust: String,
}

#[derive(Debug, Clone, Copy, PartialEq, Eq)]
pub enum Answer {
    No,
    Once,
    UntilLock,
}

pub struct Talk {
    pub language: Language,
    pub muted: bool,
    pub body: Option<Body>,
    /// The person's last words, typed or spoken.
    pub heard: String,
    /// The core's own remark while an answer is awaited.
    pub note: String,
    pub question: Option<Question>,
    /// What runs without a question now.
    pub trusted: Vec<String>,
    /// A quiet card, and how many there are with it.
    pub card: Option<CardInfo>,
    pub cards: i64,
    /// The preset of `jarvis dev`, while it is on.
    pub development: Option<DevelopmentInfo>,
    /// What becomes of the sound; told only while that preset is on.
    pub mic: Mic,
    /// The start card and the timer; told only while that preset is on.
    pub focus: Option<FocusInfo>,
    /// What came of the last local action, and what it was.
    pub action: Option<(String, ActionStatus, String)>,
    waiting: bool,
    /// Something was approved; how it went is told in a remark.
    approved: bool,
    /// It was approved just now and nothing was told of it yet.
    working: bool,
    /// The turn whose words are being shown.
    turn: i64,
    /// The last turn that a newer request took the place of.
    replaced: i64,
    /// What was shown before a remark about the core itself covered it.
    covered: Option<Body>,
    core: Core,
    chat: String,
    /// There is no model yet; the core waits for the setup.
    new: bool,
}

impl Talk {
    pub fn new(language: Language) -> Talk {
        Talk {
            language,
            muted: false,
            body: None,
            heard: String::new(),
            note: String::new(),
            question: None,
            trusted: vec![],
            card: None,
            cards: 0,
            development: None,
            mic: Mic::Closed,
            focus: None,
            action: None,
            waiting: false,
            approved: false,
            working: false,
            turn: 0,
            replaced: 0,
            covered: None,
            core: Core::Starting,
            chat: String::new(),
            new: false,
        }
    }

    pub fn learn(&mut self, update: Update) {
        match update {
            Update::Starting => self.core = Core::Starting,
            Update::Quiet(true) => self.cover(Word::NotAnswering),
            Update::Quiet(false) => self.uncover(),
            Update::StartedAgain => {
                self.uncover();
                let lost = Word::MaybeLost.say(self.language);
                let lost = if self.note == lost { lost } else { "" };
                if self.body.is_none() {
                    return self.answered(Body::Told(Word::StartedAgain, lost.to_owned()));
                }
                // What was reported last, such as the outcome of an action, stays.
                self.waiting = false;
                let again = Word::StartedAgain.say(self.language);
                self.note = format!("{again} {lost}").trim_end().to_owned();
            }
            Update::Unsent(command) => {
                self.returned(&command);
                self.waiting = false;
                self.note = Word::MaybeLost.say(self.language).to_owned();
            }
            Update::Left => {} // the window closes
            // See assistant.rs.
            Update::Version(_) | Update::Called | Update::Development(_) => {}
            Update::Stopped(reason) => {
                self.core = Core::Stopped(reason);
                self.mic = Mic::Closed;
                // Its time would stand still.
                self.focus = None;
                self.action = None;
                self.question = None;
                self.trusted.clear();
                self.card = None;
                self.cards = 0;
                self.working = false;
                self.waiting = false;
                self.note.clear();
                self.cover(words::of_reason(reason));
            }
            Update::Refused(command, problem) => {
                if problem.code == ErrorCode::Locked {
                    self.core = Core::Running(State::Locked);
                }
                // The words are still here, so nothing has to be typed again.
                if matches!(command, Command::Send { .. }) {
                    self.waiting = false;
                }
                if matches!(command, Command::ApproveQuestion { .. }) {
                    self.working = false;
                }
                self.returned(&command);
                self.body = Some(Body::Problem(problem.message));
            }
            Update::Event(event) => self.happen(event),
        }
    }

    fn happen(&mut self, event: Event) {
        match event {
            Event::Snapshot {
                language,
                state,
                muted,
                chat_id,
                configured,
                ..
            } => {
                self.uncover();
                // Another core counts its turns from the beginning.
                (self.turn, self.replaced) = (0, 0);
                self.working = false;
                // Told anew right after this, if it is on.
                self.development = None;
                self.mic = Mic::Closed;
                self.focus = None;
                self.action = None;
                self.language = Language::from_code(&language);
                self.core = Core::Running(state);
                self.muted = muted;
                self.chat = chat_id;
                if !configured {
                    self.body = Some(Body::Told(Word::NotSetUp, String::new()));
                } else if self.new {
                    self.body = None;
                }
                self.new = !configured;
                // What was being written may have ended unseen.
                if matches!(self.body, Some(Body::Writing(_))) {
                    self.body = None;
                }
                // The core withdrew what an earlier connection was asked and given.
                self.question = None;
                self.trusted.clear();
            }
            Event::StateChanged { state } => {
                let was = self.core;
                if matches!(was, Core::Running(State::Thinking | State::Speaking))
                    && state == State::Listening
                {
                    self.waiting = false;
                }
                self.core = Core::Running(state);
            }
            Event::MutedChanged { muted } => self.muted = muted,
            Event::ChatOpened { chat_id, .. } => {
                self.chat = chat_id;
                self.clear();
            }
            Event::Said { chat_id, line } if chat_id == self.chat => match line.role {
                Role::You => {
                    self.clear();
                    self.replaced = self.turn;
                    self.heard = line.text;
                    self.waiting = true;
                }
                Role::Assistant => self.answered(Body::Answer(line.text)),
            },
            Event::Writing {
                chat_id,
                turn,
                text,
                done,
            } if chat_id == self.chat => self.writing(turn, text, done),
            Event::Writing { .. }
            | Event::Said { .. }
            | Event::Level { .. }
            | Event::Closing {}
            | Event::Alive {}
            | Event::CalledUp {} => {}
            Event::CardsShown { card, count, .. } => {
                self.card = card.into_iter().next();
                self.cards = count;
            }
            Event::Notice { severity, text } => match severity {
                Severity::Error => self.answered(Body::Problem(text)),
                Severity::Warning => self.body = Some(Body::Problem(text)),
                // Remarks of the log, of interest only when nothing else comes.
                Severity::Info if self.waiting || self.approved => {
                    self.working = false;
                    self.note = text;
                }
                Severity::Info => {}
            },
            // It has a window of its own, see desk.rs.
            Event::Content { .. } => self.give_up(),
            Event::PanelShown { .. }
            | Event::PanelHidden { .. }
            | Event::LookChanged { .. }
            | Event::LessonShown { .. }
            | Event::LessonHidden {} => {}
            Event::SettingsShown { language, .. } => {
                self.language = Language::from_code(&language);
            }
            Event::RecordsShown { language, .. } => {
                self.language = Language::from_code(&language);
            }
            Event::DevelopmentShown { now } => self.development = now.into_iter().next(),
            Event::MicrophoneShown { mic } => self.mic = mic,
            Event::FocusShown { now } => self.focus = now.into_iter().next(),
            Event::ActionTold {
                asked,
                status,
                text,
            } => self.action = Some((asked, status, text)),
            // Its button stands in the view of Development.
            Event::SettingTold { id, ok, text } => {
                if id == "push_to_talk" && !ok && self.development.is_some() {
                    self.body = Some(Body::Problem(text));
                }
            }
            Event::UpdatesWanted { .. }
            | Event::SettingsAsked {}
            | Event::RecordsAsked { .. }
            | Event::WindowsAsked { .. }
            | Event::StageShown { .. }
            | Event::RecordTold { .. } => {}
            Event::Question {
                id,
                nonce,
                title,
                detail,
                danger,
                trust,
            } => {
                let warning = match danger {
                    Danger::Destructive => Some(Word::CannotBeUndone),
                    Danger::Privileged => Some(Word::ChangesSystem),
                    Danger::Low | Danger::Medium | Danger::High => None,
                };
                self.question = Some(Question {
                    id,
                    nonce,
                    title,
                    detail,
                    warning,
                    trust,
                });
            }
            Event::Trusted { labels } => self.trusted = labels,
            // Answered here, it is gone already.
            Event::QuestionClosed { id } => {
                if let Some(asked) = self.question.take_if(|asked| asked.id == id) {
                    self.body = Some(Body::Told(Word::NoLongerAsks, asked.title));
                }
            }
            Event::Refused { title } => self.body = Some(Body::Told(Word::NeedsApproval, title)),
            // The windows beside the assistant show them.
            Event::SetupShown { .. } | Event::SetupChecked { .. } | Event::SetupKept { .. } => {}
            Event::SetupNeeded {} => {
                self.answered(Body::Told(Word::KeyNeeded, String::new()));
            }
        }
    }

    fn writing(&mut self, turn: i64, text: String, done: bool) {
        match &self.body {
            // What was refused stays; the finished answer joins it.
            Some(Body::Told(Word::NeedsApproval, _)) => {}
            // Cut off: the finished line would have taken its place by now.
            Some(Body::Writing(_)) if done && turn == self.turn => {
                self.body = None;
                self.waiting = false;
            }
            _ if done || turn <= self.replaced => {}
            _ => {
                self.turn = turn;
                self.body = Some(Body::Writing(text));
                self.note.clear();
            }
        }
    }

    fn answered(&mut self, body: Body) {
        // What was refused must stay visible beside the model's own account.
        if let (Some(Body::Told(Word::NeedsApproval, what)), Body::Answer(answer)) =
            (&self.body, &body)
        {
            let both = format!("{what}\n\n{answer}");
            self.body = Some(Body::Told(Word::NeedsApproval, both));
        } else {
            self.body = Some(body);
        }
        self.waiting = false;
        self.working = false;
        self.note.clear();
    }

    /// Tells something of the core itself. An answer or a failure that it covers
    /// comes back with the core.
    fn cover(&mut self, word: Word) {
        let shown = self.body.take();
        if matches!(
            shown,
            Some(Body::Answer(_) | Body::Problem(_) | Body::Told(Word::NeedsApproval, _))
        ) {
            self.covered = shown;
        }
        self.body = Some(Body::Told(word, String::new()));
    }

    /// The remark is out of date; one that the person has put away stays away.
    fn uncover(&mut self) {
        let stopped = [
            Word::NotAnswering,
            Word::Failed,
            Word::NotFound,
            Word::NotSetUp,
            Word::AlreadyRunning,
        ];
        if matches!(&self.body, Some(Body::Told(word, _)) if stopped.contains(word)) {
            self.body = self.covered.take();
        }
    }

    /// The person sends this. A core that runs repeats it at once; until then it
    /// is seen here, with why nothing happens yet.
    pub fn send(&mut self, text: &str) {
        if matches!(self.core, Core::Starting | Core::Running(State::Connecting)) {
            self.clear();
            self.heard = text.to_owned();
            self.note = Word::WillTake.say(self.language).to_owned();
        }
    }

    /// These words are in the line again, so they no longer wait here.
    fn returned(&mut self, command: &Command) {
        if let Command::Send { text, .. } = command
            && self.heard == *text
        {
            self.heard.clear();
            self.note.clear();
        }
    }

    /// The chat that is open, for what is written into it.
    pub fn chat(&self) -> Option<String> {
        (!self.chat.is_empty()).then(|| self.chat.clone())
    }

    /// The person's answer to the question on the screen.
    pub fn decide(&mut self, answer: Answer) -> Option<Command> {
        let Question { id, nonce, .. } = self.question.take()?;
        self.approved = answer != Answer::No;
        self.working = self.approved;
        Some(if self.approved {
            let lasting = answer == Answer::UntilLock;
            Command::ApproveQuestion { id, nonce, lasting }
        } else {
            Command::CancelQuestion { id }
        })
    }

    pub fn clear(&mut self) {
        self.body = None;
        self.action = None;
        self.covered = None;
        self.heard.clear();
        self.note.clear();
        self.waiting = false;
        self.approved = false;
        self.working = false;
    }

    pub fn has_body(&self) -> bool {
        self.question.is_some()
            || self.body.is_some()
            || !self.heard.is_empty()
            || !self.note.is_empty()
    }

    /// What is asked now is taken: there is a core, and it is not locked.
    pub fn takes(&self) -> bool {
        matches!(self.core, Core::Running(state) if state != State::Locked)
    }

    /// A core is there to take requests.
    pub fn runs(&self) -> bool {
        matches!(self.core, Core::Running(_))
    }

    /// He listens for nothing now although the microphone is not switched off.
    fn unheard(&self) -> Option<Word> {
        self.development.as_ref()?;
        match self.mic {
            Mic::Waiting => Some(Word::HoldKeys),
            Mic::Closed => Some(Word::NoMicrophone),
            _ => None,
        }
    }

    pub fn stopped(&self) -> bool {
        matches!(self.core, Core::Stopped(_))
    }

    /// What JARVIS does. Not every model reports that it is thinking, but a
    /// question without an answer means the same.
    fn doing(&self) -> Core {
        match self.core {
            Core::Running(State::Listening) if self.waiting => Core::Running(State::Thinking),
            core => core,
        }
    }

    /// Speaking or thinking, so there is something to interrupt.
    pub fn busy(&self) -> bool {
        matches!(
            self.doing(),
            Core::Running(State::Thinking | State::Speaking)
        )
    }

    /// The person no longer wants the answer.
    pub fn give_up(&mut self) {
        self.waiting = false;
        self.working = false;
        self.note.clear();
    }

    pub fn status(&self) -> Word {
        if self.question.is_some() {
            return Word::Asking;
        }
        match self.doing() {
            Core::Starting => Word::Starting,
            Core::Stopped(_) => Word::Stopped,
            Core::Running(State::Listening | State::Thinking) if self.writes() => Word::Writing,
            Core::Running(State::Listening | State::Thinking) if self.working => Word::Working,
            Core::Running(State::Listening) if self.muted => Word::Muted,
            Core::Running(State::Listening) => self.unheard().unwrap_or(Word::Listening),
            Core::Running(state) => words::of_state(state),
        }
    }

    fn writes(&self) -> bool {
        matches!(self.body, Some(Body::Writing(_)))
    }

    pub fn look(&self) -> Look {
        match self.doing() {
            Core::Starting | Core::Stopped(_) => Look::Away,
            Core::Running(State::Listening) if self.muted || self.unheard().is_some() => {
                Look::Muted
            }
            Core::Running(state) => Look::Core(state),
        }
    }

    /// The microphone is listened to now, or JARVIS is speaking.
    pub fn hears(&self) -> bool {
        match self.core {
            Core::Running(State::Listening | State::Thinking) => !self.muted && !self.new,
            Core::Running(State::Speaking) => true,
            _ => false,
        }
    }

    /// No model or key has been chosen yet.
    pub fn needs_set_up(&self) -> bool {
        self.new && matches!(self.core, Core::Running(_))
    }

    /// What pressing the orb does now: always the next useful thing.
    pub fn press(&self) -> Option<(Word, Command)> {
        match self.doing() {
            Core::Starting | Core::Running(State::Locked | State::Connecting) => None,
            Core::Stopped(_) => Some((Word::TryAgain, Command::Wake {})),
            Core::Running(State::Sleeping) => Some((Word::WakeUp, Command::Wake {})),
            Core::Running(State::Thinking | State::Speaking) => {
                Some((Word::Interrupt, Command::Interrupt {}))
            }
            Core::Running(State::Listening) => Some(self.microphone()),
        }
    }

    /// One click on the ball is for the microphone, also while JARVIS speaks.
    /// Where there is none to switch it does what the orb always does.
    pub fn press_ball(&self) -> Option<(Word, Command)> {
        match self.doing() {
            Core::Running(State::Listening | State::Thinking | State::Speaking) => {
                Some(self.microphone())
            }
            _ => self.press(),
        }
    }

    pub fn microphone(&self) -> (Word, Command) {
        let word = if self.muted { Word::Unmute } else { Word::Mute };
        (word, Command::SetMuted { muted: !self.muted })
    }
}

#[cfg(test)]
mod tests {
    use super::*;
    use jarvis_protocol::{Line, Problem};

    fn running(state: State) -> Talk {
        let mut talk = Talk::new(Language::English);
        talk.learn(Update::Event(Event::Snapshot {
            name: "JARVIS".into(),
            language: "ru".into(),
            state,
            muted: false,
            configured: true,
            chat_id: "a".into(),
            lines: vec![],
            chats: vec![],
            look: crate::look::tests::plain(),
        }));
        talk
    }

    fn said(talk: &mut Talk, chat: &str, role: Role, text: &str) {
        talk.learn(Update::Event(Event::Said {
            chat_id: chat.into(),
            line: Line {
                role,
                text: text.into(),
            },
        }));
    }

    fn notice(talk: &mut Talk, severity: Severity, text: &str) {
        let text = text.into();
        talk.learn(Update::Event(Event::Notice { severity, text }));
    }

    #[test]
    fn a_question_and_its_answer() {
        let mut talk = running(State::Listening);
        assert_eq!(talk.language, Language::Russian);
        said(&mut talk, "a", Role::You, "сколько времени");
        assert_eq!(
            (talk.heard.as_str(), &talk.body),
            ("сколько времени", &None)
        );
        said(&mut talk, "a", Role::Assistant, "полдень");
        assert_eq!(talk.body, Some(Body::Answer("полдень".into())));
        assert_eq!(talk.status(), Word::Listening);
        said(&mut talk, "a", Role::You, "спасибо");
        assert_eq!(talk.body, None);
    }

    fn writing(talk: &mut Talk, chat: &str, turn: i64, text: &str, done: bool) {
        talk.learn(Update::Event(Event::Writing {
            chat_id: chat.into(),
            turn,
            text: text.into(),
            done,
        }));
    }

    #[test]
    fn the_real_use_of_the_microphone_is_told_in_development() {
        let mut talk = running(State::Listening);
        let mic = |talk: &mut Talk, mic| {
            talk.learn(Update::Event(Event::MicrophoneShown { mic }));
            (talk.status(), talk.look())
        };
        let listening = Look::Core(State::Listening);
        // Told only while the preset is on, so otherwise it says nothing.
        assert_eq!(mic(&mut talk, Mic::Waiting), (Word::Listening, listening));
        let info = DevelopmentInfo {
            project: String::new(),
            folder: String::new(),
            asks: false,
            projects: vec![],
            push_to_talk: true,
            keys: "Ctrl+Space".into(),
        };
        let now = vec![info];
        talk.learn(Update::Event(Event::DevelopmentShown { now }));
        assert_eq!(mic(&mut talk, Mic::Waiting), (Word::HoldKeys, Look::Muted));
        assert_eq!(mic(&mut talk, Mic::Heard), (Word::Listening, listening));
        let (told, _) = mic(&mut talk, Mic::Closed);
        assert_eq!(told, Word::NoMicrophone);
        let refused = |id: &str| {
            Update::Event(Event::SettingTold {
                id: id.into(),
                ok: false,
                text: "These keys cannot be read.".into(),
            })
        };
        talk.learn(refused("theme"));
        assert_eq!(talk.body, None);
        talk.learn(refused("push_to_talk"));
        let problem = Body::Problem("These keys cannot be read.".into());
        assert_eq!(talk.body, Some(problem));
        talk.learn(Update::Stopped(Reason::Failed));
        assert_eq!(talk.mic, Mic::Closed);
    }

    #[test]
    fn words_appear_as_they_are_written_and_the_line_replaces_them() {
        let mut talk = running(State::Listening);
        said(&mut talk, "a", Role::You, "hi");
        writing(&mut talk, "a", 1, "Hel", false);
        writing(&mut talk, "b", 7, "from elsewhere", false);
        writing(&mut talk, "a", 1, "Hello", false);
        assert_eq!(talk.body, Some(Body::Writing("Hello".into())));
        said(&mut talk, "a", Role::Assistant, "Hello there");
        writing(&mut talk, "a", 1, "", true);
        assert_eq!(talk.body, Some(Body::Answer("Hello there".into())));
    }

    #[test]
    fn an_answer_that_was_cut_off_leaves_nothing() {
        let mut talk = running(State::Listening);
        said(&mut talk, "a", Role::You, "hi");
        writing(&mut talk, "a", 1, "Hel", false);
        assert_eq!(talk.status(), Word::Writing);
        assert!(talk.busy());
        writing(&mut talk, "a", 1, "", true);
        assert_eq!(talk.body, None);
        assert_eq!(
            talk.status(),
            Word::Listening,
            "nothing is awaited any more"
        );
    }

    #[test]
    fn an_answer_that_was_replaced_does_not_come_back() {
        let mut talk = running(State::Listening);
        said(&mut talk, "a", Role::You, "tell me a story");
        writing(&mut talk, "a", 1, "Once", false);
        said(&mut talk, "a", Role::You, "volume up");
        writing(&mut talk, "a", 1, "Once upon", false);
        assert_eq!(talk.body, None);
        said(&mut talk, "a", Role::Assistant, "Volume increased to 62%.");
        writing(&mut talk, "a", 1, "Once upon a time", false);
        let receipt = Body::Answer("Volume increased to 62%.".into());
        assert_eq!(talk.body, Some(receipt));
        said(&mut talk, "a", Role::You, "and now?");
        writing(&mut talk, "a", 2, "Now", false);
        assert_eq!(talk.body, Some(Body::Writing("Now".into())));
    }

    #[test]
    fn what_was_done_is_still_told_after_the_core_came_back() {
        let snapshot = |talk: &mut Talk| {
            talk.learn(Update::Event(Event::Snapshot {
                name: "JARVIS".into(),
                language: "en".into(),
                state: State::Connecting,
                muted: false,
                configured: true,
                chat_id: "a".into(),
                lines: vec![],
                chats: vec![],
                look: crate::look::tests::plain(),
            }));
        };
        let done = Some(Body::Answer("Volume increased to 62%.".into()));
        let mut talk = running(State::Listening);
        said(&mut talk, "a", Role::You, "volume up");
        said(&mut talk, "a", Role::Assistant, "Volume increased to 62%.");
        talk.learn(Update::Quiet(true));
        talk.learn(Update::Quiet(false));
        assert_eq!(talk.body, done);
        talk.learn(Update::Quiet(true));
        talk.learn(Update::Starting);
        snapshot(&mut talk);
        talk.learn(Update::StartedAgain);
        assert_eq!(talk.body, done);
        assert_eq!(talk.note, Word::StartedAgain.say(Language::English));
        assert_eq!(talk.status(), Word::Connecting);
        talk.learn(Update::Stopped(Reason::Failed));
        talk.learn(Update::Starting);
        snapshot(&mut talk);
        assert_eq!(talk.body, done);
    }

    #[test]
    fn what_waits_for_the_core_is_seen_until_it_is_taken() {
        let mut talk = Talk::new(Language::English);
        talk.send("volume up");
        assert_eq!(talk.heard, "volume up");
        assert_eq!(talk.note, Word::WillTake.say(Language::English));
        assert_eq!(talk.chat(), None);
        talk.learn(Update::Stopped(Reason::Failed));
        let (text, chat_id) = ("volume up".to_owned(), None);
        talk.learn(Update::Unsent(Command::Send { text, chat_id }));
        assert_eq!(talk.heard, "", "it is in the line again");
        assert_eq!(talk.note, Word::MaybeLost.say(Language::English));
        let mut talk = running(State::Listening);
        talk.send("volume up");
        assert!(!talk.has_body(), "a core that runs repeats it");
        assert_eq!(talk.chat(), Some("a".into()));
    }

    #[test]
    fn another_conversation_does_not_appear_here() {
        let mut talk = running(State::Listening);
        said(&mut talk, "b", Role::Assistant, "from Telegram");
        assert!(!talk.has_body());
    }

    #[test]
    fn a_failure_is_never_silent() {
        let mut talk = running(State::Listening);
        notice(&mut talk, Severity::Info, "3 plugins loaded");
        assert!(!talk.has_body());
        notice(&mut talk, Severity::Error, "no connection");
        assert_eq!(talk.body, Some(Body::Problem("no connection".into())));
    }

    #[test]
    fn a_remark_is_shown_when_no_answer_came() {
        let mut talk = running(State::Sleeping);
        said(&mut talk, "a", Role::You, "hello");
        notice(&mut talk, Severity::Info, "I'm asleep");
        assert_eq!(talk.note, "I'm asleep");
    }

    #[test]
    fn a_refused_action_stays_visible_beside_the_answer() {
        let mut talk = running(State::Listening);
        let title = "Delete the file".to_owned();
        talk.learn(Update::Event(Event::Refused { title }));
        said(&mut talk, "a", Role::Assistant, "I could not do it.");
        let Some(Body::Told(Word::NeedsApproval, text)) = &talk.body else {
            panic!("{:?}", talk.body);
        };
        assert!(text.contains("Delete the file") && text.contains("could not"));
    }

    fn ask(talk: &mut Talk, id: &str, danger: Danger) {
        talk.learn(Update::Event(Event::Question {
            id: id.into(),
            nonce: format!("nonce of {id}"),
            title: "Delete the file?".into(),
            detail: "C:/a.txt".into(),
            danger,
            trust: String::new(),
        }));
    }

    #[test]
    fn an_answer_belongs_to_the_question_that_was_shown() {
        let mut talk = running(State::Listening);
        ask(&mut talk, "1", Danger::Destructive);
        assert_eq!(talk.status(), Word::Asking);
        let warning = talk.question.as_ref().unwrap().warning;
        assert_eq!(warning, Some(Word::CannotBeUndone));
        let (id, nonce) = ("1".to_owned(), "nonce of 1".to_owned());
        let lasting = false;
        let approval = Command::ApproveQuestion { id, nonce, lasting };
        assert_eq!(talk.decide(Answer::Once), Some(approval));
        assert_eq!(talk.status(), Word::Working);
        assert_eq!(talk.decide(Answer::Once), None, "one press, one answer");
        notice(&mut talk, Severity::Info, "Confirmed");
        assert_eq!(talk.note, "Confirmed");
        assert!(!talk.busy());
        assert_eq!(talk.status(), Word::Listening);
        ask(&mut talk, "2", Danger::High);
        let id = "2".to_owned();
        assert_eq!(
            talk.decide(Answer::No),
            Some(Command::CancelQuestion { id })
        );
    }

    #[test]
    fn a_question_that_ended_elsewhere_cannot_be_answered() {
        let mut talk = running(State::Listening);
        let closed = |id: &str| Update::Event(Event::QuestionClosed { id: id.into() });
        ask(&mut talk, "2", Danger::High);
        talk.learn(closed("1"));
        assert!(talk.question.is_some());
        talk.learn(closed("2"));
        assert_eq!(talk.decide(Answer::Once), None);
        assert!(matches!(
            &talk.body,
            Some(Body::Told(Word::NoLongerAsks, _))
        ));
        ask(&mut talk, "3", Danger::High);
        talk.learn(Update::Stopped(Reason::Failed));
        assert_eq!(talk.decide(Answer::Once), None);
    }

    #[test]
    fn the_orb_does_what_helps_now() {
        for (state, word) in [
            (State::Sleeping, Some(Word::WakeUp)),
            (State::Listening, Some(Word::Mute)),
            (State::Thinking, Some(Word::Interrupt)),
            (State::Speaking, Some(Word::Interrupt)),
            (State::Locked, None),
            (State::Connecting, None),
        ] {
            assert_eq!(running(state).press().map(|(word, _)| word), word);
        }
    }

    #[test]
    fn a_core_that_stops_says_why_and_can_be_tried_again() {
        let mut talk = running(State::Listening);
        talk.learn(Update::Stopped(Reason::AlreadyRunning));
        assert_eq!(talk.status(), Word::Stopped);
        assert_eq!(
            talk.body,
            Some(Body::Told(Word::AlreadyRunning, String::new()))
        );
        assert_eq!(talk.press().unwrap().0, Word::TryAgain);
    }

    #[test]
    fn a_silent_core_is_told_and_so_is_the_new_start() {
        let mut talk = running(State::Listening);
        talk.learn(Update::Quiet(true));
        assert_eq!(
            talk.body,
            Some(Body::Told(Word::NotAnswering, String::new()))
        );
        talk.learn(Update::Quiet(false));
        assert_eq!(talk.body, None);
        talk.learn(Update::Quiet(true));
        talk.learn(Update::Starting);
        talk.learn(Update::StartedAgain);
        assert_eq!(
            talk.body,
            Some(Body::Told(Word::StartedAgain, String::new()))
        );
    }

    #[test]
    fn a_command_that_was_refused_is_explained() {
        let mut talk = running(State::Listening);
        let problem = Problem {
            code: ErrorCode::Locked,
            message: "JARVIS is locked.".into(),
        };
        talk.learn(Update::Refused(Command::Interrupt {}, problem));
        assert_eq!(talk.status(), Word::Locked);
        assert!(matches!(&talk.body, Some(Body::Problem(_))));
    }
}
