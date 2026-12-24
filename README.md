# Misa no Mahou Monogatari, English Translation

*(ミサの魔法物語, Misa no Mahou Monogatari: Heartful Memories, roughly "Misa's Magical Tale")*

This is an English translation of *Misa no Mahou Monogatari*, a magical-girl raising sim released by Sammy for the
PlayStation in Japan on February 26, 1998. It never had an official English release.

This repository holds the translation's source: the build tools, the patch code and the English script (`src/text/`). It
does not contain the game. BPS patches are available in
[releases](https://github.com/moonanon/misa-no-mahou-monogatari-en/releases).

There are two independent versions, which can be used on their own or together:

- **English:** the translation.
- **Bugfix:** fixes the original game's worst bug, which locks you out of the best endings of the Justice Heroine story
  (see [The bugfix](#the-bugfix)). It keeps the Japanese text, so Japanese players can use it too.

The English text is a **Persona-style localization** with honorifics: the setting remains Japan, names are in western order (Misa
Kanbara, Haruko Sakairi), and -san, -kun, -chan, -senpai and -sensei stay. It is a localization, not a word-for-word
translation: natural English, each character's own voice, keeping the meaning, jokes and tone of the Japanese.

**Status: v1.0.** The whole script is translated and inserted, with a variable-width font. The menus, battles, calendar,
pictures, signs and staff roll are in English too, and so are the movies: their lettering is redrawn, and the speech and the
opening song have subtitles.

# About the Game

Misa Kanbara is a loud, takoyaki-loving sixth-grader whose greatest talent is falling asleep in class. She also has
enough hidden magic to save the human world, but doesn't know it. You are Philim, a fairy the Queen of the Magic Kingdom
sends to train her. (He insists that he is a fairy. Everyone else sees a homely squirrel.)

It looks like a *Princess Maker* clone, but it was probably developed with the *Tokimeki Memorial* craze of the time in
mind. There's a school calendar, weekly plans, stats, classmates and a lot of small scenes. Over about four years, from
the last year of elementary school to the third year of middle school, you plan Misa's weeks and see her through exams,
festivals, rivalries and first love.

She doesn't have to become a magical girl at all. How you raise her in elementary school
decides which of five stories she enters in middle school, and each has its own activities, stats and endings:

- **Justice Heroine:** the magical-girl story. The Seven Demons come for the human world, and Misa transforms and fights
  them in turn-based, RPG-style battles.
- **Hot-Blooded Club:** a sports manga. Misa is thrashed at kendo and swears revenge through passion and guts.
- **School Romance:** friendship, jealousy and first love, with three boys to choose from.
- **Shine! Super Idol:** Misa's rival Shima becomes a pop star, so Misa has to become a bigger one.
- **Overseas Suspense:** a Spanish princess is kidnapped, and Misa gets on a plane to rescue her.

There are eighteen endings in all.

The game's history is an interesting one. The characters are by **Akemi Takada**, the designer of *Creamy Mami*, *Kimagure Orange
Road* and *Fancy Lala*, so it looks like a 1980s magical-girl anime. **Tomo Sakurai**
(Meimi in *Saint Tail*) voices Misa and sings the opening and ending songs, and the rest of the cast
is just as well known: Kappei Yamaguchi is Philim, with Kikuko Inoue, Tomokazu Seki, Akira Ishida, Chisa Yokoyama,
Takehito Koyasu and more.

In addition to this game, there were other projects featuring Misa. The game is part of what looks like a planned small
franchise, launched across several media in half a year:

| When | What |
| --- | --- |
| October 1997 | A weekly **radio drama** starts on Nippon Broadcasting System, inside *Tomo Sakurai's Magical Girl Time*, and runs for six months. It has three parts, each following one of the game's stories: *Seven Demons*, *First Love* and *Idol Dream*. |
| February 26, 1998 | The **PlayStation game**, four months into the broadcast. The limited edition comes with 22 tarot cards of the characters. |
| March 18, April 1 and 17, 1998 | The radio drama on three **drama CDs** from Pony Canyon. |
| 1998 | A **light novel** (Asahi Sonorama) and an **official guide book** (Takarajimasha). |

There was no manga, anime, sequel or re-release, and the first pressing shipped with a
bug that made the happy ending of its own headline story impossible. Nobody seems to have written down what the plan was
or how it sold. This was the last Misa project.

## How to play

**The year.** You start by giving Misa a birthday and blood type. After that the calendar runs week by week: you choose what
she does, her stats go up or down, and events come up on their dates: the Sports Test, the shrine festival, the school
festival, Valentine's Day, graduation.

**Elementary school** is one year long, and it decides which story you get. Pick the one you want and work on the stats that
fit it.

**Middle school** is the story itself. Each one has its own activities (clubs, part-time jobs, idol work, odd jobs in Spain)
and its own extra stats, such as Justice, Passion or Fame. Tarot readings also open up, and the cards can change her stats.

**Stress** climbs as she works. Let her rest, shop or eat out before it gets high.

**Battles** only happen in the Justice Heroine story. They are turn-based: pick a spell and mind your MP. New spells come as the
story goes on.

**Tips.**
- Save often, and keep a save from the end of elementary school. It is the quickest way to see another story.
- Choices in conversations count, and some of them decide the ending.
- The game comes on two discs and tells you when to change them.

### Controls

In the English version **X confirms and O cancels**, the other way round from the Japanese game. The bugfix on its own keeps
the Japanese layout.

## Screenshots

| | | |
| --- | --- | --- |
| ![Title screen](docs/screenshots/title.png) | ![Choosing a birthday](docs/screenshots/birthday.png) | ![Philim starts the training](docs/screenshots/philim.png) |
| ![Planning the week](docs/screenshots/week.png) | ![Status screen](docs/screenshots/status.png) | ![Takoyaki at the shrine festival](docs/screenshots/festival.png) |
| ![Justice Heroine: a demon appears](docs/screenshots/demon.png) | ![Justice Heroine: battle](docs/screenshots/battle.png) | ![Hot-Blooded Club: Asuka](docs/screenshots/kendo.png) |
| ![School Romance: a Cinderella dress](docs/screenshots/romance.png) | ![Super Idol: the New Year talent show](docs/screenshots/idol.png) | ![Overseas Suspense: the white village](docs/screenshots/spain.png) |

### A few lines

> **Philim:** Ahem! From today, you train to be a magical girl under my guidance.

> **Misa:** Huff... Seven seconds flat! You see that, critter? That's what I can really do!

> **Shima:** Oh my, Kanbara-san, you're even noisier than usual today. Tee-hee.

> **Lulunoa:** Is that all you've got? You're a thousand years too early to take me on! It's over, Magical Girl Misa!

> **Philim:** (Hey, sorry for being a homely squirrel.)

## The bugfix

*(Light spoilers for the Justice Heroine story.)*

The two good endings of the Justice Heroine story ask for a Justice stat of 401 and 300. Justice starts at zero, no activity
raises it, and the eight battles that do give it add up to 200 at most. The good endings simply can't be reached, however
well you play.

The bugfix lowers the two requirements to 200 and 150. That means the best ending needs every point of Justice in the game,
and the other good one leaves some room.

## Applying the patch

You'll need your own dumps of both discs (the sizes and md5s are under [Requirements](#requirements)) and a BPS patcher like
[Flips](https://github.com/Alcaro/Flips). Pick the version you want from the
[latest release](https://github.com/moonanon/misa-no-mahou-monogatari-en/releases/latest):

| Patch | What you get |
| --- | --- |
| `misa-en-disc1.bps`, `misa-en-disc2.bps` | The English translation |
| `misa-bugfix-disc1.bps`, `misa-bugfix-disc2.bps` | The Japanese game with [the bugfix](#the-bugfix) |
| `misa-en-bugfix-disc1.bps`, `misa-en-bugfix-disc2.bps` | Both |

Open the disc 1 patch in Flips, pick your disc 1 `.bin`, and do the same for disc 2. Each patch goes on the original disc, so
don't put one on top of another. Then copy the original `.cue` files and change the file name inside each to the patched `.bin`.
If Flips says the patch isn't intended for your file, you've got a different version of the game or a bad dump.

The patches leave the movies as they are in the Japanese game. For the ones with English lettering and subtitles, you'll have to
build the discs yourself, as described below.

## Requirements

- Python 3.10 to 3.13 and the packages in [`requirements.txt`](requirements.txt): `pip install -r requirements.txt`. Newer
  versions work too, but redraw the pictures a little differently, so the checksums below won't match.
- A dump of *Misa no Mahou Monogatari (Japan) (Disc 1) (Shokai Genteiban)* as bin/cue, one MODE2/2352 data track, 661,168,368 bytes, md5 `de4b88c964e98fe83c6b492e9027fcf2`.
- A dump of *Misa no Mahou Monogatari (Japan) (Disc 2)* as bin/cue, one MODE2/2352 data track, 681,452,016 bytes, md5 `29fdc571665928afc321f3c02bdbdf58`.
- LLVM (`llvm-mc` and `llvm-objcopy`) for the build.
- PCSX-Redux and a PS1 BIOS for the headless driver (optional; see `tools/emu/README.md`).

## Building

Copy the discs' `.cue` and `.bin` files into `roms/`, keeping the original names, then run:

    python3 -m venv .venv
    .venv/bin/pip install -r requirements.txt
    .venv/bin/python tools/text/dump_script.py --out reference/text      # once: reads the Japanese script out of your discs
    .venv/bin/python tools/build.py

This writes the English version of both discs to `build/`. For the others, add `--bugfix` (Japanese text, bugs fixed) or `--both`
(English and the fixes). The movies are redrawn from your own discs the first time you build, and the finished frames are kept in
`build/movie/cache/` so that later builds go faster. If you'd rather leave the movies in Japanese, add `--no-movies`. The whole
build takes a few minutes and about 2 GB of disk space.

The English discs of v1.0 should come out as:

| Disc | md5 |
| --- | --- |
| Disc 1 | `457105bac1bca99d7db580081cc1e906` |
| Disc 2 | `6360b7e1b8b6ea687e1f78b2427873d5` |

### Optional: localized spell names

The game's spell names are English words written in katakana. However, their literal translations are a bit weird or un-cute
(e.g. White Rose Fragrance is a defense buff, while Heartful Splash is an attack buff, and nothing needs to be said of
"Fairy Wind"), so this version renames them in the style of a magical-girl anime.

| Original | Localized |
| --- | --- |
| Fairy Wind | Fairy Tempest |
| Explode | Magical Nova |
| Alpha Final | Final Radiance |
| Soul Reviver | Soul Serenade |
| White Rose Fragrance | White Rose Veil |
| Heartful Splash | Heartful Emblaze |
| Charming Princess | Princess Charm |

    .venv/bin/python tools/build.py --english-names      # or --both-names, with the bugfix

## Known issues

- **Not tested on a real console.** The game, the movies with English lettering and the swapped buttons have been checked in
  emulators only (the movies in PCSX-Redux, Beetle PSX and PCSX ReARMed).
- The patches don't include the English lettering and subtitles in the movies, so you'll need to build from source if you want those.
- The elementary school gym shirts read "HUNAN", a slip in the original art. The school is Honan, as the middle school
  shirts have it.
- The readings of some staff names in the credits are guesses.

*Misa no Mahou Monogatari* © 1998 Sammy. This is an unofficial, non-commercial fan translation, not affiliated with or
endorsed by the rights holders. Never distribute the disc images, original or patched.
