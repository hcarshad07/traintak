# TrainTak
A simple Flask-based Indian Railways dashboard Web appilication.
## Features
- **Station Search:** Search stations by name or station code and then select from matching suggestion
- **Live Station Board:** Switch between `Arrivals` and `Departures` tabs to view train numbers, names, routes and estimated IST times, also arrival/departure delays
- **Status Filter & Refresh:** Filter trains by `All`, `Delayed`, `On time`, or `Cancelled`, and reload the page with `Refresh` button.
-**In memory Cache:** Caches RailCore responses briefly in `services/cache.py` to avoid duplicate API requests.

## Live Demo link
https://drive.google.com/file/d/1KzCrjQFUQUyCNv8IwqHTjJRer6dzYBwv/view?usp=sharing

## Live Host Link
https://traintak.onrender.com/

## Local Setup
```bash
python -m venv .venv
.venv\Scripts\activate
pip install -r requirements.txt
```

Open `.env` and add your RailCore key:

```env
RAILCORE_KEY=your_key_here
```

Then start the app:

```bash
python app.py
```

Open `http://127.0.0.1:5000` in your browser. If `RAILCORE_KEY` is left empty, the app starts cleanly with a setup notice and deosn't make API calls or show fake live data.

## Running Tests
```bash
python -m unittest discover -s tests -v
```

## Credits
- Data from [RailCore Developer API](https://railcore.tech/).
- Independent project, not affialiated with Indian Railways, IRCTC or the Ministry of Railways.
