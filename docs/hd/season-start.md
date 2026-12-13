# NCAA Football 11 · Campus 2026

## Start playing

1. Extract the entire ZIP into a new folder. You need Python 3.9 or later.
2. Open **Play.command** on macOS or **Play.cmd** on Windows. On Linux, or
   to launch manually, run `python3 serve.py --open` in the extracted folder.
   The launcher checks the files before opening the player.
3. Keep the terminal window open during play. If your browser does not open
   or lacks WebGPU, open [the local player](http://127.0.0.1:8622/) in Chrome.
4. Keep using the same address, browser and profile to access your saves.
   Save in the game before closing the tab. Stop the server with Ctrl+C.

Choose your own uncompressed US PS2 disc image (SLUS_219.32), then press **Play**.
Your ISO stays on this device. The download includes no game disc or memory card.

- Before choosing the ISO, open **Player settings → Display → Playback timing**.
  The default **60 Hz display** plays sound and video 0.1% faster to reduce
  repeated frames. Choose **Original speed (59.94 Hz)** for original timing.
  Your browser remembers this choice. If it cannot open the 60 Hz audio
  clock, the player falls back to original speed.
- **Play Now** uses 2026 player names and numbers on an untouched FBS roster.
  You can turn these off in **Player settings** before starting.
- Open **Menu → Player rosters** to search by name, exact number or position.
  Choose **All schools** to search the 120 opening rosters together.
  Select a school under a result to jump to that player in the team list.
  **Back to results**, Escape or the controller’s B button restores your
  search, filter and page. Press Escape or B again to return to the menu.
  Choose **Unnamed players** to find the four original reserve slots
  without verified names. Use position and number to tell them apart
  from players who share a number.
  Try `USF Van Buren`, `USF QB #3` or `LSU WR Brown #2` to narrow the results.
  In a single roster you can combine a last name and number, like `Brown #2`.
  If a school name doubles as a surname, select the school from the list
  to browse its full roster.
  **In-game spelling differs** pairs each full name with its game label.
  For a printable list sorted by school and jersey, open [shortened-names.csv](shortened-names.csv).
  During a recognized Play Now or Dynasty game, the two loaded teams appear first.
  Choose **Both teams · Loaded game** to find a player on either side by
  school, position, number or name. Selecting a school in these results opens
  the loaded team's roster, including any saved edits. **Back to results**
  restores the search and page.
  **2026 opening rosters** always shows the reference list, even on an older save.
- **Dynasty** uses a separate card for realignment. Select **Dynasty 2026 card**
  before choosing the ISO. See the [Dynasty guide](dynasty-2026.md).
- **Sound** starts on Automatic for new users. To adjust delay, open **Menu →
  Audio** during play. Automatic can briefly add input delay during a
  scene change after a quick load. Choose a fixed buffer to disable this.
  **Menu → Stats** shows recent frame delivery and audio gaps.
  Automatic starts at 120 ms. After a quick load, the player can queue up
  to twelve extra fields for about 2.5 seconds to smooth the transition.
  This can add up to 200 ms of input delay. The normal sound target then
  becomes 160 ms. Automatic can allow up to 16 ms more when the video
  queue runs low. Select a fixed value before loading to skip these changes.
- **Picture** defaults to 720p output and 1× internal rendering. Use fullscreen
  for the largest view. The game keeps its selected resolution when resizing
  the window. The browser scales the image to fit without stretching it.
  Choose 480p in Display for lower graphics load on smaller devices.
  Custom school marks, field artwork and featured uniforms
  are on by default.
- **Menu → Diagnostics** shows the average refresh rate, the slowest second
  and any audio gaps. Check how many full seconds reached 59 updates and
  how long the largest gap between updates lasted.
- **Saves** live in this browser. Back up the card before changing devices,
  clearing browser storage or using a new profile.

### Stadium announcer

Choose **Menu → Audio → Stadium announcer** in Play Now or Dynasty. Select
**Captions** or **Voice + captions**. The choice is saved in this browser.
The default is **Off**. Voice mode uses a local English voice on the
device. If none is available, the captions still work. The original
game commentary continues and may overlap with the new voice.

In **Voice + captions**, choose an installed English voice or leave
**Local voice** on **Automatic**. Use **Preview voice** to check the mix
before returning to play. **Announcer volume** affects only the added
voice. The browser remembers your settings. If your chosen voice becomes
unavailable, the player uses another local English voice or captions alone.

The announcer introduces the quarterbacks, reads selected running and
passing results from the score ticker and calls changes in the quarter
or score. It also recognizes sacks, incomplete passes, drops, pass
breakups, interceptions, forced fumbles and recoveries. A fumble
recovery alone does not tell the announcer whether possession changed.
When a ticker surname identifies a player in the active game,
you hear the full name. On a paired call the receiver must be on the
passer's team and the tackler on the opposing team. When a runner or
passer appears by number, the announcer can still name the receiver
or tackler if only one player on either roster has that surname.
Ambiguous surnames stay short. Number-only saves keep their numbers.

The announcer uses confirmed score changes to call touchdowns, field
goals, ties and lead changes. Extra points and two-point conversions
require a recent touchdown by the same team. After a pause or a gap in
coverage it can give just the score. A successful quick load clears the
previous game's announcements.

You’ll also hear the next down when the ticker agrees with the
yardage on the play. Older saves without player
names use jersey numbers for introductions. The announcer can repeat an identical result
when a new down and distance confirm the play. It skips unrecognized
plays and can miss back-to-back gains that both leave first and ten. Opening the player menu
stops a call. To replay the introduction, switch the announcer off and
back on while the score is 0–0 in the first quarter.

### Launch help

If the launcher reports a busy port, close the previous player's terminal
window before opening this version. If files are missing, extract the full
ZIP into a new folder. For a manual launch, run `python3 serve.py` and visit
[the local player](http://127.0.0.1:8622/) in Chrome.

The [Year 1 schedule](schedule-2026.csv) lists all games by week and flags moved and substitute matchups.

After the conference championships, open the [Dynasty bracket](dynasty-2026.md)
and choose **Playoff field** to review bids and bowl invitation changes before
starting the playoff. Return to the Dynasty schedule to play or simulate games.
Reopen **Playoff field** for live results or **Selection day** for the
original rankings and bids saved in this browser.

In the bracket, hover over a team or move keyboard focus to its name.
Teal highlights trace its games through the final or its elimination.
A “Winner of” label marks a possible matchup. Select the team for scores,
opponents and venues, then choose **Back to playoff** to return to the same row.

Choose **2026 conferences** to find a school's current league and original
team list. Preview home and away colors there and adjust available equipment
before kickoff. Select the jersey in Play Now. The standalone [playoff mode](playoff-mode.md) keeps its own
results. Use the [uniform guide](season-uniforms.md) for equipment options.

See the [performance report](season-performance.md) for measured frame
rates, audio gaps and test conditions.
