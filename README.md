# Mouse Profile Recorder

This macOS command-line tool records global mouse-click coordinates into named
profiles and can replay any saved profile later.

## Run it

```sh
python3 read_coordinates.py
```

Choose **Save a new profile**, enter a profile/file name, and left- or
right-click the points you want to record. Press **Escape** to leave save mode.
Choose **Run a saved profile** to select and replay those clicks in the original
order. Press **Escape** at any time to cancel playback. Once playback begins,
deliberately moving the mouse also stops the sequence before the next click.

Playback runs once at normal speed by default. Before playback, enter `c` only
if you want to change the speed, repeat the profile, or add time between runs.
The **Manage profiles** menu shows profile details and provides simple click
editing, rename, and delete actions. The click editor can remove accidental
clicks, change their order, or preview one step without running the entire
profile.
Profile details also show how many playback attempts completed and the result
of the most recent run.

Profiles are JSON files created in the local `profiles/` directory. That
directory is ignored by Git so machine-specific coordinates are not committed.
New profiles remember the main display size and warn before running if that
size has changed. When it changes, you can scale the coordinates for that run,
use the original coordinates, or cancel. Scaling never modifies the saved
profile.

## macOS permission

macOS may require permission before a terminal can observe or generate global
input. If clicks are not captured or replayed, enable the terminal application
under **System Settings > Privacy & Security > Accessibility**, then restart the
terminal.

## Project structure

- `read_coordinates.py` starts the application.
- `mouse_profiles/cli.py` contains menus and user prompts.
- `mouse_profiles/automation.py` handles recording, playback, and click editing.
- `mouse_profiles/storage.py` validates and saves profile JSON files.
- `mouse_profiles/models.py` defines the shared profile data types.
