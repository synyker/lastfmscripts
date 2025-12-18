import requests
from datetime import datetime, timezone
import time
from typing import Optional, Dict, Set
import urllib3
import os

# Disable SSL warnings for self-signed certificates
urllib3.disable_warnings(urllib3.exceptions.InsecureRequestWarning)


class LastFmArtistFetcher:
    def __init__(self, api_key: str, username: str):
        """
        Initialize Last.fm artist fetcher

        Args:
            api_key: Your Last.fm API key
            username: Last.fm username to fetch data for
        """
        self.api_key = api_key
        self.username = username
        self.base_url = "http://ws.audioscrobbler.com/2.0/"

    def get_top_artists(self, period: str = "alltime", limit: int = 500) -> list:
        """
        Fetch top artists for a user

        Args:
            period: Time period (7day, 1month, 3month, 6month, 12month, alltime)
            limit: Number of artists to fetch per page (max 500)

        Returns:
            List of artists with play counts
        """
        all_artists = []
        page = 1
        total_pages = 1
        consecutive_errors = 0

        while page <= total_pages:
            params = {
                'method': 'user.getTopArtists',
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

                if 'topartists' not in data or 'artist' not in data['topartists']:
                    break

                artists = data['topartists']['artist']
                if isinstance(artists, dict):
                    artists = [artists]

                all_artists.extend(artists)
                consecutive_errors = 0  # Reset error counter on success

                # Check if there are more pages
                if '@attr' in data['topartists']:
                    total_pages = int(data['topartists']
                                      ['@attr'].get('totalPages', 1))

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

        print(f"\nFetched {len(all_artists)} artists from Last.fm")
        return all_artists


class NavidromeArtistChecker:
    def __init__(self, navidrome_url: str, username: str, password: str):
        """
        Initialize Navidrome artist checker

        Args:
            navidrome_url: URL to Navidrome instance (e.g., https://navidrome.example.com)
            username: Navidrome username
            password: Navidrome password
        """
        self.base_url = navidrome_url.rstrip('/')
        self.username = username
        self.password = password
        self.session = requests.Session()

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
                verify=False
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

    def get_all_artists(self) -> Dict[str, dict]:
        """
        Get all artists from Navidrome

        Returns:
            Dictionary with artist names and metadata
        """
        artists = {}

        try:
            params = {
                'u': self.username,
                'p': self.password,
                'c': 'navidrome',
                'f': 'json',
                'v': '1.12.0'
            }

            # Get all artists
            print("Fetching artists from Navidrome...")
            response = self.session.get(
                f"{self.base_url}/rest/getArtists.view",
                params=params,
                verify=False
            )
            response.raise_for_status()
            data = response.json()

            if 'subsonic-response' not in data or data['subsonic-response'].get('status') != 'ok':
                print(
                    f"Error getting artists: {data.get('subsonic-response', {})}")
                return artists

            artists_data = data['subsonic-response'].get('artists', {})

            # Handle indexed response
            artist_indices = artists_data.get('index', [])
            if isinstance(artist_indices, dict):
                artist_indices = [artist_indices]

            all_artists_list = []
            for index in artist_indices:
                artists_in_index = index.get('artist', [])
                if isinstance(artists_in_index, dict):
                    artists_in_index = [artists_in_index]
                all_artists_list.extend(artists_in_index)

            print(f"Found {len(all_artists_list)} artists")

            # Build artist dictionary
            for artist in all_artists_list:
                artist_name = artist.get('name', 'Unknown')
                artists[artist_name] = {
                    'id': artist.get('id'),
                    'name': artist_name,
                    'albumCount': artist.get('albumCount', 0)
                }

            print(f"Loaded {len(artists)} artists into dictionary")
            return artists

        except Exception as e:
            print(f"Error fetching artists from Navidrome: {e}")
            import traceback
            traceback.print_exc()
            return artists

    def find_missing_artists(self, lastfm_artists: Dict[str, int]) -> Dict[str, int]:
        """
        Find which Last.fm artists are missing from Navidrome

        Args:
            lastfm_artists: Dictionary of artists from Last.fm with play counts

        Returns:
            Dictionary of missing artists with play counts
        """
        navidrome_artists = self.get_all_artists()
        missing = {}

        print(
            f"\nComparing {len(lastfm_artists)} Last.fm artists with {len(navidrome_artists)} Navidrome artists...")

        for artist_name, play_count in lastfm_artists.items():
            # Try exact match first
            if artist_name not in navidrome_artists:
                # Try fuzzy matching (case-insensitive)
                found = False
                artist_lower = artist_name.lower()

                for nav_artist in navidrome_artists.keys():
                    if nav_artist.lower() == artist_lower:
                        found = True
                        break

                if not found:
                    missing[artist_name] = play_count

        return missing


def main():
    # Last.fm Configuration
    LASTFM_API_KEY = os.getenv("LASTFM_API_KEY")
    LASTFM_USERNAME = os.getenv("LASTFM_USERNAME")

    # Navidrome Configuration
    NAVIDROME_URL = os.getenv("NAVIDROME_URL", "http://localhost:4533")
    NAVIDROME_USERNAME = os.getenv("NAVIDROME_USERNAME")
    NAVIDROME_PASSWORD = os.getenv("NAVIDROME_PASSWORD")

    print("="*60)
    print("Last.fm → Navidrome Missing Artists Checker")
    print("="*60)

    # Fetch artists from Last.fm
    print("\n🎤 Fetching top artists from Last.fm...")
    lastfm_fetcher = LastFmArtistFetcher(LASTFM_API_KEY, LASTFM_USERNAME)
    top_artists = lastfm_fetcher.get_top_artists(period="alltime", limit=500)

    # Convert to dictionary format
    lastfm_artists = {}
    for artist in top_artists:
        artist_name = artist.get('name', 'Unknown')
        playcount = int(artist.get('playcount', 0))
        lastfm_artists[artist_name] = playcount

    if not lastfm_artists:
        print("No artists found on Last.fm!")
        return

    # Check Navidrome
    print("\n🎵 Checking Navidrome instance...")
    navidrome_checker = NavidromeArtistChecker(
        NAVIDROME_URL,
        NAVIDROME_USERNAME,
        NAVIDROME_PASSWORD
    )

    if not navidrome_checker.authenticate():
        print("Failed to authenticate with Navidrome!")
        return

    # Find missing artists
    print("\n🔍 Finding missing artists...")
    missing_artists = navidrome_checker.find_missing_artists(lastfm_artists)

    # Display results
    print("\n" + "="*60)
    print(f"📊 RESULTS")
    print("="*60)
    print(f"Total artists listened to: {len(lastfm_artists)}")
    print(
        f"Artists in Navidrome: {len(lastfm_artists) - len(missing_artists)}")
    print(f"Missing artists: {len(missing_artists)}")

    if missing_artists:
        print(f"\n❌ Missing Artists ({len(missing_artists)}):")
        print("-" * 60)

        # Sort by play count
        sorted_missing = sorted(missing_artists.items(),
                                key=lambda x: x[1], reverse=True)

        # Display top 50 in terminal
        for i, (artist_name, play_count) in enumerate(sorted_missing, 1):
            print(f"{i}. {artist_name} ({play_count} plays)")

            if i >= 50:
                print(
                    f"\n... and {len(sorted_missing) - 50} more missing artists")
                break

        # Write all missing artists to file
        print(
            f"\n💾 Writing all {len(sorted_missing)} missing artists to missing_artists.txt...")
        with open('missing_artists.txt', 'w', encoding='utf-8') as f:
            f.write("Missing Artists from Navidrome\n")
            f.write("=" * 60 + "\n")
            f.write(f"Total missing: {len(sorted_missing)}\n")
            f.write(
                f"Generated: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}\n")
            f.write("=" * 60 + "\n\n")

            for i, (artist_name, play_count) in enumerate(sorted_missing, 1):
                f.write(f"{i}. {artist_name} ({play_count} plays)\n")

        print("✓ Successfully wrote missing artists to missing_artists.txt")

    else:
        print("\n✓ All your favorite artists are in Navidrome!")

    print("\n" + "="*60 + "\n")


if __name__ == "__main__":
    main()
