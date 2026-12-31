# Changelog

## 1.8.3

- **Setup:** builds again on Macs with Apple's macOS 15 developer tools, and with the macOS 14 ones. It stopped with build errors.
- **macOS 14:** the game no longer calls a macOS 15 function when it prepares its shaders.
- **Road signs:** they no longer glow in Palmont's daylight.
- **Combined world (Setup's World choice):** the world map now shows Rockport, and the arrow is where your car is. The crossing between Palmont and Rockport has pillars and one sea, shows both shores early and fades the light instead of switching it. The far building fronts no longer float over the sea at the bridge. Updating rebuilds your Combined world, so it takes longer than usual.

## 1.8.2

- **New profile:** the name box comes filled in, and the name pad can be reopened after closing it (pad A or Square; B backs out).
- **Palmont water:** new water with sky reflections, sun glints and small waves, On by default. Switch it off in F10 > Picture > Palmont water.
- **Daylight in Palmont:** with the day and night clock on, the day now looks like day instead of a bright night. The night is unchanged. Switch it off in F10 > Picture > Palmont daylight.
- **Combined world (Setup's World choice):** the opening chase now plays at night to match the cinematic after it, and Palmont has fewer stalls.
- **Street lamps:** lighter on the graphics card.
- **F10 menu buttons:** on a PlayStation pad, Triangle now goes back and Circle resets a setting to its default (the two are swapped). Xbox pads work as before.
- **F10 menu size:** the menu now grows with a large window.
- **Live streaming:** a short stall in the video encoder no longer stops the stream.
- **TV surround sound:** if surround fails to start, for example on a TV that has just woken, the game now tries it again a few times instead of staying in stereo.

## 1.8.1

- **Car paint by day:** fixed bright red flashes on the car under street lamps that are switched off.

## 1.8.0

- **First launch after an update:** a progress line appears within about 2 seconds while graphics are prepared, and the game is ready sooner.
- **New profile:** the name screen and the save prompt accept pad A and Enter again, and a resting mouse pointer no longer changes the choice.
- **Combined world (Setup's World choice):** the coast fog is now built from your own files, and light rain no longer shows a bright wet-road step where Rockport meets Palmont.
- **120 Hz simulation:** F10 now has a "120 Hz simulation" row for 120 Hz displays. It is Off by default.

## 1.7.2

- **Crash reports:** if the game crashes, it now stops right away while it saves the crash report.

## 1.7.1

- **Rear-view mirror:** no longer spills outside its frame at 4K.

## 1.7.0

- **Graphics menu:** F10 now lists every graphics addition in its own row, with what it does and its measured frame-rate cost; rows that need another setting say which one. The retail presets turn the additions off.

## 1.6.1

- **Busted scene:** its shaders are now prepared while the game loads, so the first busted scene no longer pauses to build them.
- **Updating:** fixed a rare update failure reported right after a successful update.

## 1.6.0

- **HDR highlights:** with HDR on, bright highlights keep their detail instead of clipping to white.
- **Notch area:** with Fill notch area on, the minimap marker and the rear-view mirror stay inside the HUD and its frame.
- **Career opening movie:** fits a 16:9 screen without spilling past the edges.
- **Going back to an older version:** run that version's Setup again.

## 1.5.0

- **Day and night on by default:** the in-game clock moves the sky and lighting from day to night. You can turn it off in F10 > Picture > Day-night lighting (applies at the next start).
- **Warm street lamps:** with Neutral lighting, street lamps and the cars they light take a warm white.
- **Going back to an older version:** run that version's Setup again.

## 1.4.0

- **Pause when the controller drops:** if your controller disconnects during a race, or the Mac sleeps and wakes, the race pauses in the F10 menu.
- **Low DualSense battery:** at 10 % or less, the F10 menu shows a line about it and a race starts with a short note.
- **Signed updates:** from this version on, Update now accepts only updates signed for this project.
- **Fixed:** Fill notch area also fills the screen in races; changing car reflection, paint or contact shadow options during a race no longer freezes the game for up to a second; the mouse pointer hides while you use a controller; problem reports also hide your Mac's name and user name; Setup says exactly which `NFSC.exe` it accepts.
- **Going back to an older version:** run that version's Setup again.

## 1.3.0

- **Fill notch area:** new F10 > Display option, off by default, for borderless full screen beside the camera notch (applies at the next start).
- **Installing from discs:** Setup asks for every disc, update and game file up front, lists everything missing in one message, and has Add another disc.
- **Fixed:** DualSense button changes stay after a restart; a moved game folder no longer stops updates; plain disk-full message; an interrupted update opens Setup to repair it.
- **Going back to an older version:** run that version's Setup again.

## 1.2.0

- **Sharper rear-view mirror:** with the game's Rearview Mirror option on, the mirror shows the same buildings and scenery detail as the main view. The option stays off until you turn it on.
- **Skippable credits:** Back closes the credits from the menu and at the end of the career.
- **Fixed:** traffic headlights no longer paint bright patches on the road at midday with the day-night clock on; F12 screenshots no longer freeze the picture for a moment.
- **Going back to an older version:** run that version's Setup again.

## 1.1.0

- **Send to GitHub:** F10 > Help > Report a problem can now preview your report and post it to Carbon's GitHub issues, or open the issue form. Your home folder paths are hidden first, and nothing is sent without your choice.
- **Update now works inside Carbon:** the in-game update hands over to the new version, checks that it is the announced one and newer than yours, and ignores redirects from the version feed.
- **Setup takes the same inputs as Most Wanted's:** a .7z of your PC game, and a mounted or copied original disc folder with the same helper controls as an .iso. The PC picker no longer offers an Xbox 360 .iso as the base game, and Setup checks unusual files, archives and free space before it starts.
- **Rumble Off is fully off:** the triggers and the controller light are left alone too. Rumble goes to the controller you are playing with and moves to another one if you unplug it.
- **No stuck keys:** Shift, Ctrl and Alt are released when you switch away from the game, and menu keys are released when you change controller.
- **120 Hz screens:** the game speed follows the screen when you move it between a 60 Hz and a 120 Hz display.
- **Safer career autosave:** a failed save can be tried again and no longer blocks the next one.
- **Fixed:** F12 screenshots no longer contain unrelated pixels; Dolby output is no longer silent at the lowest audio latency; movie sound stays in step after a stall; F10 Surround matches the game's Audio menu; the daylight no longer jumps at 06:00 and 18:00; career races follow their own clock; a 15 second pause in the background no longer files a hang report; boss reward picks are no longer cut short; the minimap atlas turns on only when its maps are valid; hang reports keep the menu state that explains them; the correct build number shows in reports.

## 1.0.1

- **Update now fixed:** Update now could stop with "The prepared update folder or its retained tools failed verification" when your game files were copied from a USB stick, network share or another computer.

## 1.0.0

First release of NFS Carbon Native for Apple Silicon Macs.

- **Carbon on your Mac:** Setup builds a native app from your own Need for Speed: Carbon PC game. Metal renderer,
  CoreAudio sound, widescreen. It installs alone: only your Carbon folder is needed.
- **Controllers:** PlayStation buttons by default on PlayStation pads and Xbox buttons on other pads. **F10 > Controls > Button layout** also offers PC. DualSense, DualShock 4 and other
  controllers macOS supports; rumble.
- **Picture and looks:** 4K and 16:9, anti-aliasing, a frame limit, contact shadows (Off by default; an F10 Picture row), lacquered paint, chrome and glass.
- **Sound:** surround on by default, with a limiter against clipping.
- **Settings and updates:** the F10 settings menu, and Check for updates / Update now inside the game.
- **Coming later:** Rockport and Palmont in one world. Most Wanted has its own repository: [nfs-most-wanted-mac](https://github.com/elforeign/nfs-most-wanted-mac).
