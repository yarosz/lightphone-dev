---
name: lp3-mock-flow
description: This skill should be used when showing someone how a LightOS Tool's screens look or flow before they are built, or when they can't see local files. It mocks LP3 screens in the device font, mixes them with real screencaps, and outputs a captioned storyboard PNG and a GIF, then sends them to the person's phone over Tailscale or opens them on the Mac. Typical requests are "show me a mock", "show me the full sequence as a gif", "give me 10 options for this screen" and "I can't see it, send it to my phone".
---

# Mock LP3 screens and show the flow

Two scripts in `scripts/`: `mockflow.py` (Pillow) draws the frames, the storyboard and the GIF from a
JSON spec; `deliver.sh` gets them to the person. Real screens come from the lp3-device skill (a
screencap of the Tool on the phone or emulator).

## Steps

1. **Get the device font once.** Mocks drawn in a desktop font look narrower than the phone and hide
   labels that won't fit. Pull it from the emulator or phone (under the lp3-device rules):
   `adb -s <serial> pull /system/fonts/Roboto-Regular.ttf ~/.cache/lp3-mock/`
2. **Use real screens wherever they exist.** Take screencaps of the screens that already exist, and mock
   only what's new or changed. A real screen with one detail changed (a title, a number) is a
   `screenshot` frame with `edits`.
3. **Write the spec** (below) next to where the output should go, in a scratch folder. One frame per
   step, each with a caption saying what the person does or sees: "3. The offer. Tap NO for not now."
   Number the steps; a branch ("Or: someone else took them first") gets no number.
4. **Run it:** `python3 scripts/mockflow.py spec.json`. It prints the storyboard and GIF paths, and a
   `WARN` for a bar label wider than half the bottom bar or page text running into the bar. Treat a
   warning as a real problem: the LP3 truncates the label ("KEEP WAI..."). `--check` only warns.
5. **Look at the storyboard yourself** (Read the PNG) before sending: wrong text, overlaps, a frame
   in the wrong order. Check every real screencap for personal data (names, numbers, messages) before
   it leaves the Mac.
6. **Deliver** (below), and say in the reply which frames are real and which are mocks, and that mocks
   approximate the device.

For "give me N options": one `mock` frame per option, a caption naming the option, `"per_row": 5`, and
send the storyboard plus each frame (`<name>-NN.png`).

## Spec

```json
{
  "name": "offer",                 // output names: offer-storyboard.png, offer.gif, offer-01.png...
  "out": "out",                    // folder, relative to the spec
  "seconds": 3.2,                  // per GIF frame
  "per_row": 7,                    // storyboard columns (default: all in one row)
  "frames": [
    {"screenshot": "home.png", "caption": "1. Open the Tool."},
    {"screenshot": "board.png", "edits": [{"box": [200, 10, 880, 110], "text": "Your move · 1d"}],
     "caption": "6. The Game starts."},
    {"mock": {"title": "Find an opponent", "back": true,
              "items": [{"row": "Waiting for an opponent"},       // white: something you can tap
                        {"line": "Expires in 7d"},                // lightened: status or note
                        {"question": "Play at 1 day per move?", "sub": "You are waiting at 3 days."},
                        {"big": "1 day", "sub": "per move"},
                        {"gap": 40}],
              "bar": ["YES", "NO"]},                              // or {"center": "CANCEL"}
     "caption": "3. The offer."}
  ]
}
```

Item kinds follow LightOS conventions: a `row` is white and tappable (`"lightened": true` greys it), a
`line` is a lightened status or note (`"white": true` for a heading), bottom-bar actions are capitals.
Sizes are calibrated to a 1080x1240 LP3 screencap.

**Show where the finger lands.** A frame's `"tap"` draws Android's "Show taps" dot on what the person
touches next: the text of a row, line or bar label on that frame (`"tap": "Find an opponent"`,
`"tap": "YES"`), `"back"` for the back arrow, or `[x, y]`. The GIF holds the screen as read, then shows
the dot for `"tap_seconds"` (default 0.9) before the next frame; the storyboard and frame PNG show the
dot. A text that matches nothing on the frame is a `WARN`. Put a tap on every frame that leads to the
next one by a touch, so the flow reads without the captions.

### Flowchart layout, for flows that branch

A row of frames reads as one straight path. When the flow branches (YES and NO lead to different
screens), loops back, or crosses between two phones (one player asks, the other answers), use the
flowchart layout instead: `"layout": "flow"`, an `id` and `"at": [column, row]` on each frame, and
`edges` naming the action that leads from one frame to the next. Give each phone its own row, and say
which phone in the captions. Keep the default layout for a straight path: arrows add nothing there.

```json
{
  "name": "swap", "layout": "flow",
  "frames": [
    {"id": "ask",  "at": [0, 0], "mock": {...}, "caption": "Your phone: asked once."},
    {"id": "wait", "at": [1, 0], "mock": {...}, "caption": "Waiting for them."},
    {"id": "them", "at": [0, 1], "mock": {...}, "caption": "Their phone: the question."}
  ],
  "edges": [
    {"from": "ask", "to": "wait", "label": "YES"},
    {"from": "ask", "to": "them", "label": "sent to the other phone"}
  ]
}
```

Arrows run straight between neighbours in a row or a column, and bend through the gap otherwise.
Keep labels to the words on the button or the event ("YES", "back arrow", "they said yes"). The GIF
still plays the frames in spec order.

## Deliver

Rex can't tell which client sent the last message. `rex client list` shows every connected client
(Mac apps, the iOS app) but has no "last input" field, so ask instead of guessing.

1. `scripts/deliver.sh where` lists the connected Rex apps whose device answers a Tailscale ping now
   (this Mac's own app always counts). One line: the person is there; send without asking (`open` for
   this Mac). No Rex at all: they're at this Mac.
2. More than one line: ask once per session where they are, offering only those devices, and reuse
   the answer until they say they've moved. Reachable is not the same as present: a Mac's Rex app stays
   connected while its owner is away, so the ping only narrows the list.
   A device the person never reads on (an always-on build box) goes in `~/.config/lp3-mock/never`, one
   name per line; `where` leaves it out, and it gets files only when they name it.
3. For a phone or another machine, `scripts/deliver.sh devices` lists Taildrop targets. Send to the
   device's own Tailscale entry, not the Rex app's node: the Rex iOS app joins the tailnet as a
   separate device, and files sent there don't reach the Files app. If it isn't clear which entry is
   the person's device, ask once and reuse it.
   `scripts/deliver.sh taildrop <device> <storyboard> <gif> [frames...]`
4. Tell them what you sent and where it lands ("Files, under Tailscale"). Taildrop only reaches the
   person's own devices; never send to a device you didn't confirm.
