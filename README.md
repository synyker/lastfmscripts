# Last.fm Scripts

Collection of Python scripts for analyzing Last.fm listening data and comparing with Navidrome libraries.

## Scripts

### `lastfm_albums_before_1990.py`
Fetches your top albums from Last.fm and filters those released before 1990 (or any specified year).

### `lastfm_listening_time.py`
Calculates total listening time, tracks, and top artists/albums/songs for a given year.

### `lastfm_navidrome_missing_albums.py`
Compares your Last.fm listened albums with your Navidrome library to find missing albums.

### `lastfm_navidrome_missing_artists.py`
Compares your Last.fm top artists with your Navidrome library to find missing artists.

### `search_helsinki_libraries.py`
Searches Helsinki library system (Helmet) for albums from a list.

## Setup

### Virtual Environment

```bash
# Create virtual environment
python3 -m venv .

# Activate
source bin/activate

# Install dependencies
pip install -r requirements.txt
```

### Configuration

Copy `.env.example` to `.env` and add your credentials:

```bash
cp .env.example .env
```

Edit `.env`:
```
LASTFM_API_KEY=your_api_key_here
LASTFM_USERNAME=your_username_here
NAVIDROME_URL=https://navidrome.yourdomain.com
NAVIDROME_USERNAME=your_navidrome_username
NAVIDROME_PASSWORD=your_navidrome_password
```
