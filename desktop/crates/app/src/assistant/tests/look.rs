//! What design/LOOK.md promises, measured on what is really drawn: every letter
//! of every window, in three languages and two sizes. No picture is made, so
//! this needs no graphics driver.

use std::borrow::Cow;
use std::cell::RefCell;
use std::collections::{BTreeMap, BTreeSet, HashMap};
use std::sync::{Arc, Mutex};

use gpui_kit::{
    AtlasKey, AtlasTextureId, AtlasTile, DevicePixels, FontId, GlyphId, PlatformAtlas,
    PlatformHeadlessRenderer, Quad, Scene, TextRun, TileId,
};

use super::windows::{self, Filled, LANGUAGES, Way, paper};
use super::*;

/// A rectangle in the points of the screen: left, top, right, bottom.
type Area = [f32; 4];

fn area(bounds: Bounds<gpui_kit::ScaledPixels>) -> Area {
    let (from, to) = (bounds.origin, bounds.bottom_right());
    [from.x, from.y, to.x, to.y].map(|one| one.0)
}

/// A letter, or a small picture of one colour, where it is drawn.
#[derive(Clone)]
struct Sign {
    order: u32,
    at: Area,
    /// Nothing of it is seen outside of this.
    seen: Area,
    color: Hsla,
    letter: Option<(FontId, GlyphId)>,
    size: f32,
}

#[derive(Default)]
struct Drawing {
    signs: Vec<Sign>,
    quads: Vec<Quad>,
}

thread_local! {
    static DRAWN: RefCell<Drawing> = RefCell::default();
}

/// Remembers which letter is on which tile.
#[derive(Default)]
struct Tiles {
    known: Mutex<(HashMap<AtlasKey, AtlasTile>, BTreeMap<TileId, AtlasKey>)>,
}

impl PlatformAtlas for Tiles {
    fn get_or_insert_with<'a>(
        &self,
        key: AtlasKey,
        build: &mut dyn FnMut() -> gpui_kit::Result<Option<(Size<DevicePixels>, Cow<'a, [u8]>)>>,
    ) -> gpui_kit::Result<Option<AtlasTile>> {
        if let Some(tile) = self.known.lock().unwrap().0.get(&key) {
            return Ok(Some(*tile));
        }
        let Some((size, _)) = build()? else {
            return Ok(None);
        };
        let mut known = self.known.lock().unwrap();
        let tile = AtlasTile {
            texture_id: AtlasTextureId {
                index: 0,
                kind: key.texture_kind(),
            },
            tile_id: TileId(known.0.len() as u32 + 1),
            padding: 0,
            bounds: Bounds {
                origin: Point::default(),
                size,
            },
        };
        known.0.insert(key.clone(), tile);
        known.1.insert(tile.tile_id, key);
        Ok(Some(tile))
    }

    fn remove(&self, _: &AtlasKey) {}
    fn remove_where(&self, _: &mut dyn FnMut(&AtlasKey) -> bool) {}
    fn texture_bytes(&self, _: AtlasTextureId) -> usize {
        0
    }
    fn take_glyphs_invalidated(&self) -> bool {
        false
    }
}

/// The points of the picture that the system leaves free on every side of a
/// letter. With them a space would be a sign too, and lie on its neighbours.
const FREE: f32 = if cfg!(target_os = "macos") { 1.0 } else { 0.0 };

/// Draws nothing and keeps what it was to draw.
struct Reader(Arc<Tiles>);

impl Reader {
    fn read(&self, scene: &Scene) {
        let keys = &self.0.known.lock().unwrap().1;
        let sign = |order, tile: &AtlasTile, at, seen, color| {
            let [mut left, mut top, mut right, mut bottom] = area(at);
            let (letter, size) = match keys.get(&tile.tile_id) {
                Some(AtlasKey::Glyph(one)) => {
                    // One more where the letter stands between two points.
                    let more = if one.subpixel_variant.x > 0 {
                        FREE
                    } else {
                        0.0
                    };
                    (left, top) = (left + FREE, top + FREE);
                    (right, bottom) = (right - FREE - more, bottom - FREE);
                    if left >= right || top >= bottom {
                        return None; // a space
                    }
                    (
                        Some((one.font_id, one.glyph_id)),
                        f32::from(one.font_size) * one.scale_factor,
                    )
                }
                _ => (None, 0.0),
            };
            Some(Sign {
                order,
                at: [left, top, right, bottom],
                seen: area(seen),
                color,
                letter,
                size,
            })
        };
        let plain = scene.monochrome_sprites.iter();
        let plain = plain.filter_map(|one| {
            sign(
                one.order,
                &one.tile,
                one.bounds,
                one.content_mask.bounds,
                one.color,
            )
        });
        let fine = scene.subpixel_sprites.iter();
        let fine = fine.filter_map(|one| {
            sign(
                one.order,
                &one.tile,
                one.bounds,
                one.content_mask.bounds,
                one.color,
            )
        });
        DRAWN.set(Drawing {
            signs: plain.chain(fine).collect(),
            quads: scene.quads.clone(),
        });
    }
}

impl PlatformHeadlessRenderer for Reader {
    fn render_scene_to_image(
        &mut self,
        scene: &Scene,
        _: Size<DevicePixels>,
    ) -> gpui_kit::Result<image::RgbaImage> {
        self.read(scene);
        Ok(image::RgbaImage::new(1, 1))
    }

    fn render_scene(&mut self, scene: &Scene, _: Size<DevicePixels>) -> gpui_kit::Result<()> {
        self.read(scene);
        Ok(())
    }

    fn sprite_atlas(&self) -> Arc<dyn PlatformAtlas> {
        self.0.clone()
    }
}

fn reader() -> gpui_kit::Result<Option<Box<dyn PlatformHeadlessRenderer>>> {
    Ok(Some(Box::new(Reader(Arc::default()))))
}

type Letters = HashMap<(FontId, GlyphId), char>;

/// Which sign stands for a letter, in every font that the windows use.
fn letters(shown: &mut Filled) -> Letters {
    const ALL: &str = "abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789\
        абвгдеёжзийклмнопрстуфхцчшщъыьэюяАБВГДЕЁЖЗИЙКЛМНОПРСТУФХЦЧШЩЪЫЬЭЮЯ\
        .,:;!?-+%°()/·›‘’ʻʼ«»\"…";
    let weights = [
        FontWeight::NORMAL,
        FontWeight::MEDIUM,
        FontWeight::SEMIBOLD,
        FontWeight::BOLD,
    ];
    let mut found = HashMap::new();
    let read = |_, window: &mut Window, _: &mut App| {
        for weight in weights {
            let mut font = window.text_style().font();
            font.weight = weight;
            for one in ALL.chars() {
                let run = TextRun {
                    len: one.len_utf8(),
                    font: font.clone(),
                    color: black(),
                    background_color: None,
                    underline: None,
                    strikethrough: None,
                };
                let text = one.to_string().into();
                let line = window
                    .text_system()
                    .shape_line(text, px(14.0), &[run], None);
                for run in &line.runs {
                    let signs = run.glyphs.iter().map(|sign| (run.font_id, sign.id));
                    found.extend(signs.map(|sign| (sign, one)));
                }
            }
        }
    };
    shown.cx.update_window(shown.window, read).unwrap();
    found
}

impl Drawing {
    fn of(shown: &mut Filled) -> Drawing {
        shown.cx.capture_screenshot(shown.window).unwrap();
        DRAWN.take()
    }

    /// The letters of the same line near this one, from the left.
    fn line(&self, sign: &Sign, letters: &Letters) -> Vec<(f32, char)> {
        let middle = |one: &Sign| (one.at[1] + one.at[3]) / 2.0;
        let near = |one: &&Sign| {
            (middle(one) - middle(sign)).abs() < sign.size * 0.6
                && (one.at[0] - sign.at[0]).abs() < sign.size * 10.0
        };
        let read = |one: &Sign| {
            let known = one.letter.and_then(|letter| letters.get(&letter));
            (one.at[0], known.copied().unwrap_or('▪'))
        };
        let mut line: Vec<_> = self.signs.iter().filter(near).map(read).collect();
        line.sort_by(|a, b| a.0.total_cmp(&b.0));
        line
    }

    fn around(&self, sign: &Sign, letters: &Letters) -> String {
        self.line(sign, letters)
            .into_iter()
            .map(|one| one.1)
            .collect()
    }

    /// What is painted behind the middle of a sign.
    fn behind(&self, sign: &Sign, paper: Hsla) -> Hsla {
        let [left, top, right, bottom] = sign.at;
        let (x, y) = ((left + right) / 2.0, (top + bottom) / 2.0);
        let holds = |[left, top, right, bottom]: Area| {
            (left..right).contains(&x) && (top..bottom).contains(&y)
        };
        let mut under: Vec<_> = self
            .quads
            .iter()
            .filter(|quad| {
                quad.order <= sign.order
                    && holds(area(quad.bounds))
                    && holds(area(quad.content_mask.bounds))
            })
            .collect();
        under.sort_by_key(|quad| quad.order);
        let colors = under
            .into_iter()
            .filter_map(|quad| quad.background.as_solid());
        colors.fold(paper, |below, color| below.blend(color))
    }
}

fn light(color: Hsla) -> f32 {
    let color = color.to_rgb();
    let part = |value: f32| {
        if value <= 0.04045 {
            value / 12.92
        } else {
            ((value + 0.055) / 1.055).powf(2.4)
        }
    };
    0.2126 * part(color.r) + 0.7152 * part(color.g) + 0.0722 * part(color.b)
}

/// How well one color stands out on another, from 1 to 21, as in WCAG 2.
fn contrast(one: Hsla, other: Hsla) -> f32 {
    let (one, other) = (light(one), light(other));
    (one.max(other) + 0.05) / (one.min(other) + 0.05)
}

/// Texts that end in "…" already when the core or the window writes them.
fn shortened(language: &str) -> String {
    let told = serde_json::to_string(windows::told(language)).unwrap();
    let all = [&told, include_str!("../../words.rs")].concat();
    all.chars().filter(|one| !one.is_whitespace()).collect()
}

/// What is longer than its window: there a line may stand half behind the edge,
/// and one scrolls to it.
fn scrolls(name: &str) -> bool {
    ["settings", "setup", "panel system"]
        .iter()
        .any(|one| name.starts_with(one))
}

/// Every place where a text is cut, or put on top of another one.
fn cuts(
    name: &str,
    way: Way,
    drawing: &Drawing,
    letters: &Letters,
    shortened: &str,
) -> BTreeSet<String> {
    let (mut found, mut lines) = (BTreeSet::new(), BTreeSet::new());
    let mut tell = |what: &str, sign: &Sign| {
        if !lines.insert((what.to_owned(), sign.at[3] as i32 / 20)) {
            return; // the same line
        }
        let line = drawing.around(sign, letters);
        found.insert(format!(
            "{name}, {}, {} %: {what}: {line}",
            way.language, way.scale
        ));
    };
    for sign in &drawing.signs {
        let [left, top, right, bottom] = sign.at;
        let seen = sign.seen;
        // The hook of a "J" may hang out of its line a little.
        let slack = (sign.size * 0.1).max(1.0);
        if left < seen[0] - slack || right > seen[2] + slack {
            tell("cut at the side", sign);
        }
        if !scrolls(name) && (top < seen[1] - slack || bottom > seen[3] + slack) {
            tell("cut above or below", sign);
        }
        let dots = sign.letter.and_then(|letter| letters.get(&letter)) == Some(&'…');
        // The first words of what was copied: only to see which text is meant.
        if dots && name != "copied" {
            let line = drawing.line(sign, letters).into_iter();
            let before: String = line
                .filter(|one| one.0 < sign.at[0])
                .map(|one| one.1)
                .collect();
            let last = before.chars().count().saturating_sub(2);
            let end: String = before.chars().skip(last).chain(Some('…')).collect();
            if !shortened.contains(&end) {
                tell("shortened", sign);
            }
        }
    }
    // Letters stand beside each other. Where one lies on another, two texts do.
    let mut signs: Vec<_> = drawing
        .signs
        .iter()
        .filter(|one| one.letter.is_some())
        .collect();
    signs.sort_by(|a, b| a.at[0].total_cmp(&b.at[0]));
    let wide = |[left, top, right, bottom]: Area| (right - left).max(0.0) * (bottom - top).max(0.0);
    for (i, one) in signs.iter().enumerate() {
        for other in &signs[i + 1..] {
            if other.at[0] >= one.at[2] {
                break;
            }
            let both = [
                one.at[0].max(other.at[0]),
                one.at[1].max(other.at[1]),
                one.at[2].min(other.at[2]),
                one.at[3].min(other.at[3]),
            ];
            if wide(both) > 0.4 * wide(one.at).min(wide(other.at)) {
                tell("one text on another", one);
            }
        }
    }
    found
}

/// Letters that are hard to see where they stand.
fn pale(name: &str, way: Way, drawing: &Drawing, letters: &Letters, _: &str) -> BTreeSet<String> {
    let (mut found, mut lines) = (BTreeSet::new(), BTreeSet::new());
    for sign in &drawing.signs {
        let middle = (sign.at[1] + sign.at[3]) / 2.0;
        // Behind the edge of what scrolls; or "smaller", which a lesson that is
        // shown whole does not offer.
        if middle > sign.seen[3] || name == "lesson" && sign.letter.is_none() {
            continue;
        }
        let behind = drawing.behind(sign, paper(way.theme));
        let has = contrast(behind.blend(sign.color), behind);
        // A picture needs less than a letter to be recognised.
        let enough = if sign.letter.is_some() { 4.5 } else { 3.0 };
        if has < enough && lines.insert(sign.at[3] as i32 / 20) {
            let line = drawing.around(sign, letters);
            found.insert(format!(
                "{name}, {:?}, {:?}: {has:.1}: {line}",
                way.theme, way.accent
            ));
        }
    }
    found
}

type Check = fn(&str, Way, &Drawing, &Letters, &str) -> BTreeSet<String>;

/// The same for each of these windows in each of these ways, side by side.
fn everywhere(ways: Vec<Way>, names: &[String], checks: &[Check]) -> BTreeSet<String> {
    std::thread::scope(|all| {
        let work = ways.into_iter().map(|way| {
            all.spawn(move || {
                let mut found = BTreeSet::new();
                let shortened = shortened(way.language);
                for name in names {
                    let mut shown = windows::open(name, way, reader);
                    let drawing = Drawing::of(&mut shown);
                    assert!(drawing.signs.len() > 5, "{name} is empty");
                    let letters = letters(&mut shown);
                    found.extend(
                        checks
                            .iter()
                            .flat_map(|it| it(name, way, &drawing, &letters, &shortened)),
                    );
                }
                found
            })
        });
        let work: Vec<_> = work.collect();
        work.into_iter()
            .flat_map(|one| one.join().unwrap())
            .collect()
    })
}

/// In dark at 100 % and in light at 150 %, so that both are looked at. In
/// low-resource mode, where the same texts stand still.
#[test]
fn no_text_is_cut_off_and_every_one_can_be_read() {
    let ways = LANGUAGES.into_iter().flat_map(|language| {
        [(Theme::Dark, 100), (Theme::Light, 150)].map(|(theme, scale)| Way {
            language,
            theme,
            accent: Accent::Cyan,
            low: true,
            scale,
        })
    });
    let found = everywhere(ways.collect(), &windows::all(), &[cuts, pale]);
    assert!(found.is_empty(), "{found:#?}");
}

/// Every accent, where it lies under a text or is one.
#[test]
fn every_accent_can_be_read() {
    let accents = [
        Accent::Blue,
        Accent::Violet,
        Accent::Green,
        Accent::Orange,
        Accent::Pink,
    ];
    let ways = accents.into_iter().flat_map(|accent| {
        [Theme::Dark, Theme::Light, Theme::Contrast].map(|theme| Way {
            language: "en",
            theme,
            accent,
            low: true,
            scale: 100,
        })
    });
    let names = [
        "card plan",
        "question delete",
        "question hands",
        "version",
        "panel system",
        "list items",
        "settings general",
        "settings plugins",
        "setup rights",
        "tour 0",
    ];
    let found = everywhere(ways.collect(), &names.map(String::from), &[pale]);
    assert!(found.is_empty(), "{found:#?}");
}

/// Sizes of text and corners come from `look.rs`, so that one number changes
/// every window. A size that is worked out from a drawing may stand there.
#[test]
fn sizes_and_corners_are_the_agreed_ones() {
    let folder = std::path::Path::new(env!("CARGO_MANIFEST_DIR")).join("src");
    let mut found = Vec::new();
    for file in std::fs::read_dir(folder).unwrap() {
        let path = file.unwrap().path();
        if path.extension().is_none_or(|kind| kind != "rs") {
            continue;
        }
        let source = std::fs::read_to_string(&path).unwrap();
        for (number, line) in source.lines().enumerate() {
            let own = ["text_size(", "rounded(", "text_size = ", "radius = "]
                .iter()
                .filter_map(|call| line.split_once(call))
                .filter_map(|(_, rest)| rest.split_once('('))
                .any(|(unit, size)| {
                    matches!(unit, "dp" | "px")
                        && size.starts_with(|one: char| one.is_ascii_digit())
                        && !size.contains('*')
                });
            if own {
                found.push(format!(
                    "{}:{}: {}",
                    path.display(),
                    number + 1,
                    line.trim()
                ));
            }
        }
    }
    assert!(found.is_empty(), "{found:#?}");
}
