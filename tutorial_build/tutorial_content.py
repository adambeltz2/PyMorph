"""Narration and shot plan for the PyMorph Studio tutorial video."""

VOICE = "en-US-BrianNeural"
RATE = "+5%"
FPS = 30
WIDTH = 1920
HEIGHT = 1080
APP_HEIGHT = 960

SCENES = [
    {
        "id": "intro",
        "title": "Overview",
        "shot": "shot_overview.png",
        "lead": 0.70,
        "tail": 0.95,
        "narration": (
            "Meet PyMorph Studio. It connects to your data files and helps you clean, "
            "combine, and summarize them. The workflow on screen has eight steps. "
            "Select any step to see a live preview."
        ),
    },
    {
        "id": "source",
        "title": "Connect a data file",
        "shot": "shot_source.png",
        "lead": 0.45,
        "tail": 0.70,
        "narration": (
            "Let us start with a data connection. Select the Load orders step. "
            "On the right, you can see the file path, the format, and the first rows of data."
        ),
    },
    {
        "id": "files",
        "title": "Add more files",
        "shot": "shot_filebrowser.png",
        "lead": 0.45,
        "tail": 0.70,
        "narration": (
            "To add another file, choose Add step, then Load a file. Pick a file from this "
            "browser, or upload one from your computer. CSV, Excel, JSON, and text files all work."
        ),
    },
    {
        "id": "join",
        "title": "Join two tables",
        "shot": "shot_join.png",
        "lead": 0.45,
        "tail": 0.70,
        "narration": (
            "Next, join orders to regions. Both tables share the region column. PyMorph matches "
            "rows on region and adds the manager and target to every order. "
            "The preview now shows forty rows and nine columns."
        ),
    },
    {
        "id": "filter",
        "title": "Filter rows",
        "shot": "shot_filter.png",
        "lead": 0.45,
        "tail": 0.70,
        "narration": (
            "Now keep only the paid orders. In the filter step, choose the status column and set "
            "it to equal Paid. The preview drops from forty rows to twenty four."
        ),
    },
    {
        "id": "derive",
        "title": "Add a calculated column",
        "shot": "shot_derive.png",
        "lead": 0.45,
        "tail": 0.70,
        "narration": (
            "Next, calculate revenue. This step multiplies units by unit price and rounds the "
            "result to two decimals. The new revenue column appears at the end of the table."
        ),
    },
    {
        "id": "aggregate",
        "title": "Summarize rows",
        "shot": "shot_aggregate.png",
        "lead": 0.45,
        "tail": 0.70,
        "narration": (
            "Now summarize the table. Group rows by region and manager. Then add up revenue and "
            "units sold, and count the orders. Only four rows remain. "
            "West has the highest revenue, at two thousand nine hundred fifty one."
        ),
    },
    {
        "id": "sort",
        "title": "Sort rows",
        "shot": "shot_sort.png",
        "lead": 0.45,
        "tail": 0.70,
        "narration": (
            "Sort the summary by revenue, from highest to lowest. West comes first, then East, "
            "South, and North. The workflow now runs from raw files to a clean summary."
        ),
    },
    {
        "id": "run",
        "title": "Run and export",
        "shot": "shot_run.png",
        "lead": 0.45,
        "tail": 0.80,
        "narration": (
            "The last step is Export. Choose a path and a format. Press Run to run every step and "
            "write the file. Previews never change your files. This run wrote the summary as a CSV file."
        ),
    },
    {
        "id": "more",
        "title": "More prepare steps",
        "shot": "shot_addmodal.png",
        "lead": 0.45,
        "tail": 0.70,
        "narration": (
            "PyMorph has more prepare steps. Choose columns, rename columns, append rows, or "
            "remove duplicate rows. Each new step shows its result at once."
        ),
    },
    {
        "id": "save",
        "title": "Save the workflow",
        "shot": "shot_saveas.png",
        "lead": 0.45,
        "tail": 0.70,
        "narration": (
            "Save the workflow as a PyMorph project file. Open it later to run it again, or to "
            "change any step. The project stores the steps and settings, but not the data itself."
        ),
    },
    {
        "id": "outro",
        "title": "Recap",
        "shot": "shot_recap.png",
        "lead": 0.50,
        "tail": 2.60,
        "narration": (
            "That is the core flow: connect, join, filter, add a column, summarize, sort, and "
            "export. Open the Regional Sales Report example and try each step yourself."
        ),
    },
]
