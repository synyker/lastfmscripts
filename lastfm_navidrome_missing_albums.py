import requests
from datetime import datetime, timezone
import time
from typing import Optional, Dict, Set
import urllib3
import os

# Disable SSL warnings for self-signed certificates
urllib3.disable_warnings(urllib3.exceptions.InsecureRequestWarning)


class LastFmAlbumFetcher:
    def __init__(self, api_key: str, username: str):
        """
        Initialize Last.fm album fetcher

        Args:
            api_key: Your Last.fm API key
            username: Last.fm username to fetch data for
        """
        self.api_key = api_key
        self.username = username
        self.base_url = "http://ws.audioscrobbler.com/2.0/"

    def get_top_albums(self, period: str = "alltime", limit: int = 500) -> list:
        """
        Fetch top albums for a user

        Args:
            period: Time period (7day, 1month, 3month, 6month, 12month, alltime)
            limit: Number of albums to fetch per page (max 500)

        Returns:
            List of albums with play counts
        """
        all_albums = []
        page = 1
        total_pages = 1
        consecutive_errors = 0

        while page <= total_pages:
            params = {
                'method': 'user.getTopAlbums',
                'user': self.username,
                'api_key': self.api_key,
                'format': 'json',
                'period': period,
                'limit': limit,
                'page': page
            }

            try:
                response = requests.get(self.base_url, params=params)
                response.raise_for_status()
                data = response.json()

                if 'topalbums' not in data or 'album' not in data['topalbums']:
                    break

                albums = data['topalbums']['album']
                if isinstance(albums, dict):
                    albums = [albums]

                all_albums.extend(albums)
                consecutive_errors = 0  # Reset error counter on success

                # Check if there are more pages
                if '@attr' in data['topalbums']:
                    total_pages = int(
                        data['topalbums']['@attr'].get('totalPages', 1))

                if page >= total_pages:
                    break

                if page % 5 == 0:
                    print(f"Fetching page {page}/{total_pages}...")

                page += 1
                time.sleep(0.2)  # Rate limiting

            except Exception as e:
                consecutive_errors += 1
                print(f"Error fetching page {page}: {e}")

                # If we get too many consecutive errors, stop
                if consecutive_errors >= 3:
                    print(
                        f"Too many consecutive errors, stopping at page {page}")
                    break

                # Backoff and retry
                time.sleep(1)
                page += 1

        print(f"\nFetched {len(all_albums)} albums from Last.fm")
        return all_albums

    def get_recent_albums(self, from_timestamp: int = None, to_timestamp: int = None) -> Dict[str, int]:
        """
        Fetch all albums from recent tracks

        Args:
            from_timestamp: Unix timestamp for start date (optional)
            to_timestamp: Unix timestamp for end date (optional)

        Returns:
            Dictionary with album keys and play counts
        """
        albums = {}
        page = 1
        total_pages = None

        # If no timestamps provided, use all time
        if from_timestamp is None or to_timestamp is None:
            from_timestamp = 0
            to_timestamp = int(datetime.now(timezone.utc).timestamp())

        while True:
            params = {
                'method': 'user.getRecentTracks',
                'user': self.username,
                'api_key': self.api_key,
                'format': 'json',
                'from': from_timestamp,
                'to': to_timestamp,
                'limit': 200,
                'page': page
            }

            try:
                response = requests.get(self.base_url, params=params)
                response.raise_for_status()
                data = response.json()

                if 'recenttracks' not in data or 'track' not in data['recenttracks']:
                    break

                if total_pages is None and '@attr' in data['recenttracks']:
                    total_pages = int(
                        data['recenttracks']['@attr'].get('totalPages', 1))

                tracks = data['recenttracks']['track']
                if isinstance(tracks, dict):
                    tracks = [tracks]

                for track in tracks:
                    # Skip now playing tracks
                    if isinstance(track, dict) and '@attr' in track and 'nowplaying' in track['@attr']:
                        continue

                    album_name = track.get('album', {})
                    if isinstance(album_name, dict):
                        album_name = album_name.get('#text', 'Unknown')
                    else:
                        album_name = str(album_name)

                    artist_name = track.get('artist', {})
                    if isinstance(artist_name, dict):
                        artist_name = artist_name.get('#text', 'Unknown')
                    else:
                        artist_name = str(artist_name)

                    # Create album key
                    album_key = f"{artist_name} - {album_name}"
                    albums[album_key] = albums.get(album_key, 0) + 1

                if page >= total_pages:
                    break

                if page % 10 == 0:
                    print(f"Fetching page {page}/{total_pages}...", flush=True)

                page += 1
                time.sleep(0.1)

            except Exception as e:
                print(f"Error fetching page {page}: {e}")
                break

        print(f"\nFound {len(albums)} unique albums from recent tracks")
        return albums


class NavidromeAlbumChecker:
    def __init__(self, navidrome_url: str, username: str, password: str):
        """
        Initialize Navidrome album checker

        Args:
            navidrome_url: URL to Navidrome instance (e.g., http://localhost:4533)
            username: Navidrome username
            password: Navidrome password
        """
        self.base_url = navidrome_url.rstrip('/')
        self.username = username
        self.password = password
        self.session = requests.Session()
        self.auth_token = None

    def authenticate(self) -> bool:
        """
        Authenticate with Navidrome and get auth token

        Returns:
            True if authentication successful, False otherwise
        """
        try:
            params = {
                'u': self.username,
                'p': self.password,
                'c': 'navidrome',
                'f': 'json',
                'v': '1.12.0'
            }

            response = self.session.get(
                f"{self.base_url}/rest/ping.view",
                params=params,
                verify=False  # Ignore SSL verification for self-signed certs
            )
            response.raise_for_status()
            data = response.json()

            if 'subsonic-response' in data and data['subsonic-response'].get('status') == 'ok':
                print("✓ Successfully authenticated with Navidrome")
                return True
            else:
                print(f"✗ Authentication failed: {data}")
                return False

        except Exception as e:
            print(f"✗ Error authenticating with Navidrome: {e}")
            return False

    def get_all_albums(self) -> Dict[str, dict]:
        """
        Get all albums from Navidrome by querying the search endpoint

        Returns:
            Dictionary with album keys and metadata
        """
        albums = {}

        try:
            # Use search with empty query to get all albums
            # This is a workaround for Navidrome's Subsonic API

            # Try pagination through getAlbumList
            print("Fetching albums using getAlbumList...")

            params = {
                'u': self.username,
                'p': self.password,
                'c': 'navidrome',
                'f': 'json',
                'v': '1.12.0',
                'type': 'alphabeticalByName',
                'size': 500
            }

            offset = 0
            page = 1

            while True:
                params['offset'] = offset

                try:
                    response = self.session.get(
                        f"{self.base_url}/rest/getAlbumList2.view",
                        params=params,
                        verify=False,
                        timeout=30
                    )
                    response.raise_for_status()
                    data = response.json()

                    if 'subsonic-response' not in data or data['subsonic-response'].get('status') != 'ok':
                        print(f"Error: {data.get('subsonic-response', {})}")
                        break

                    albums_list = data['subsonic-response'].get(
                        'albumList2', {}).get('album', [])

                    if not albums_list:
                        break

                    if isinstance(albums_list, dict):
                        albums_list = [albums_list]

                    for album in albums_list:
                        artist = album.get('artist', 'Unknown')
                        album_name = album.get('name', 'Unknown')
                        album_key = f"{artist} - {album_name}"

                        albums[album_key] = {
                            'id': album.get('id'),
                            'artist': artist,
                            'name': album_name
                        }

                    if len(albums_list) < 500:
                        break

                    offset += 500
                    page += 1

                    if page % 5 == 0:
                        print(
                            f"Fetching batch {page}... ({len(albums)} albums so far)")

                    time.sleep(0.1)

                except Exception as e:
                    print(f"Error fetching batch {page}: {e}")
                    break

            print(f"\nFound {len(albums)} albums in Navidrome")
            return albums

        except Exception as e:
            print(f"Error fetching albums from Navidrome: {e}")
            import traceback
            traceback.print_exc()
            return albums

    def find_missing_albums(self, lastfm_albums: Dict[str, int]) -> Dict[str, int]:
        """
        Find which Last.fm albums are missing from Navidrome

        Args:
            lastfm_albums: Dictionary of albums from Last.fm

        Returns:
            Dictionary of missing albums with play counts
        """
        navidrome_albums = self.get_all_albums()
        missing = {}

        print(
            f"\nComparing {len(lastfm_albums)} Last.fm albums with {len(navidrome_albums)} Navidrome albums...")

        for album_key, play_count in lastfm_albums.items():
            # Try exact match first
            if album_key not in navidrome_albums:
                # Try fuzzy matching (case-insensitive)
                found = False
                album_key_lower = album_key.lower()

                for nav_key in navidrome_albums.keys():
                    if nav_key.lower() == album_key_lower:
                        found = True
                        break

                if not found:
                    missing[album_key] = play_count

        return missing


def main():
    # Last.fm Configuration
    LASTFM_API_KEY = os.getenv("LASTFM_API_KEY")
    LASTFM_USERNAME = os.getenv("LASTFM_USERNAME")

    # Navidrome Configuration
    NAVIDROME_URL = os.getenv("NAVIDROME_URL", "http://localhost:4533")
    NAVIDROME_USERNAME = os.getenv("NAVIDROME_USERNAME", "admin")
    NAVIDROME_PASSWORD = os.getenv("NAVIDROME_PASSWORD", "password")

    print("="*60)
    print("Last.fm → Navidrome Album Checker")
    print("="*60)

    # Fetch albums from Last.fm
    print("\n📚 Fetching listened albums from Last.fm...")
    lastfm_fetcher = LastFmAlbumFetcher(LASTFM_API_KEY, LASTFM_USERNAME)

    # Use top albums endpoint (faster than recent tracks)
    print("Using top albums endpoint (faster)...")
    top_albums = lastfm_fetcher.get_top_albums(period="alltime", limit=500)

    # Convert to dictionary format
    lastfm_albums = {}
    for album in top_albums:
        artist_name = album.get('artist', {})
        if isinstance(artist_name, dict):
            artist_name = artist_name.get('name', 'Unknown')
        else:
            artist_name = str(artist_name)

        album_name = album.get('name', 'Unknown')
        playcount = int(album.get('playcount', 0))

        album_key = f"{artist_name} - {album_name}"
        lastfm_albums[album_key] = playcount

    if not lastfm_albums:
        print("No albums found on Last.fm!")
        return

    # Check Navidrome
    print("\n🎵 Checking Navidrome instance...")
    navidrome_checker = NavidromeAlbumChecker(
        NAVIDROME_URL,
        NAVIDROME_USERNAME,
        NAVIDROME_PASSWORD
    )

    if not navidrome_checker.authenticate():
        print("Failed to authenticate with Navidrome!")
        return

    # Find missing albums
    print("\n🔍 Finding missing albums...")
    missing_albums = navidrome_checker.find_missing_albums(lastfm_albums)

    # Display results
    print("\n" + "="*60)
    print(f"📊 RESULTS")
    print("="*60)
    print(f"Total albums listened to: {len(lastfm_albums)}")
    print(f"Albums in Navidrome: {len(lastfm_albums) - len(missing_albums)}")
    print(f"Missing albums: {len(missing_albums)}")

    if missing_albums:
        print(f"\n❌ Missing Albums ({len(missing_albums)}):")
        print("-" * 60)

        # Sort by play count
        sorted_missing = sorted(missing_albums.items(),
                                key=lambda x: x[1], reverse=True)

        for i, (album_key, play_count) in enumerate(sorted_missing, 1):
            print(f"{i}. {album_key} ({play_count} plays)")

            if i >= 50:  # Show top 50
                if len(sorted_missing) > 50:
                    print(
                        f"\n... and {len(sorted_missing) - 50} more missing albums")
                break

        # Write all missing albums to file
        print(
            f"\n📝 Writing all {len(sorted_missing)} missing albums to missing_albums.txt...")
        try:
            with open("missing_albums.txt", "w", encoding="utf-8") as f:
                f.write("=" * 80 + "\n")
                f.write(f"MISSING ALBUMS FROM NAVIDROME\n")
                f.write(f"Total: {len(sorted_missing)} albums\n")
                f.write("=" * 80 + "\n\n")

                for i, (album_key, play_count) in enumerate(sorted_missing, 1):
                    f.write(f"{i}. {album_key} ({play_count} plays)\n")

            print("✓ Successfully wrote missing_albums.txt")
        except Exception as e:
            print(f"✗ Error writing to file: {e}")
    else:
        print("\n✓ All your listened albums are in Navidrome!")

    print("\n" + "="*60 + "\n")


if __name__ == "__main__":
    main()
