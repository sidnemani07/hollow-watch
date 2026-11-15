# Make a standalone app (no Python needed to run it)

    pip install pyinstaller
    pyinstaller --onefile --name HollowWatch --add-data "hollow_watch/static:hollow_watch/static" app.py

On Windows use a semicolon instead of a colon in --add-data:

    pyinstaller --onefile --name HollowWatch --add-data "hollow_watch/static;hollow_watch/static" app.py

Your app is then in `dist/` (HollowWatch.exe on Windows). Build on the same
operating system you want to run it on.
