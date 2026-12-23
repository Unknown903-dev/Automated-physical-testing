# Mouse Profile Recorder

This macOS command-line tool records global left-click coordinates into named
profiles and can replay any saved profile later.

## Run it

```sh
python3 read_coordinates.py
```

Choose **Save a new profile**, enter a profile/file name, and click the points
you want to record. Press **Escape** to leave save mode. Choose **Run a saved
profile** to select and replay those clicks in the original order.

Profiles are JSON files created in the local `profiles/` directory. That
directory is ignored by Git so machine-specific coordinates are not committed.

## macOS permission

macOS may require permission before a terminal can observe or generate global
input. If clicks are not captured or replayed, enable the terminal application
under **System Settings > Privacy & Security > Accessibility**, then restart the
terminal.
