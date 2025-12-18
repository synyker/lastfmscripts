import requests
from datetime import datetime, timezone
import time
from typing import Optional
from dotenv import load_dotenv
import os

# Load environment variables from .env file
load_dotenv()


class LastFmStats:
    def __init__(self, api_key: str, username: str):
        """
        Initialize Last.fm stats fetcher

        Args:
            api_key: Your Last.fm API key
            username: Last. fm username to fetch data for
        """
        self.api_key = api_key
        self.username = username
        self.base_url = "http://ws.audioscrobbler.com/2.0/"

    def get_recent_tracks(self, from_timestamp: int, to_timestamp: int, page: int = 1) -> dict:
        """
        Fetch recent tracks for a given time period

        Args:
            from_timestamp: Unix timestamp for start date
            to_timestamp: Unix timestamp for end date
            page: Page number for pagination

        Returns:
            JSON response from Last. fm API
        """
        params = {
            'method': 'user.getRecentTracks',
            'user': self.username,
            'api_key': self.api_key,
            'format': 'json',
            'from': from_timestamp,
            'to': to_timestamp,
            'limit': 200,  # Max per page
            'page': page,
            'extended': 0  # Don't use extended mode to avoid API issues
        }

        response = requests.get(self.base_url, params=params)
        response.raise_for_status()
        return response.json()

    def calculate_listening_time(self, year: int, avg_track_length: int = 210) -> dict:
        """
        Calculate total listening time for a given year

        Args:
            year: The year to calculate stats for
            avg_track_length: Average track length in seconds (default: 3.5 minutes = 210 seconds)

        Returns:
            Dictionary with listening statistics
        """
        # Create timestamps for the year
        start_date = datetime(year, 1, 1, 0, 0, 0, tzinfo=timezone.utc)

        # If it's the current year, use today's date as end date
        now = datetime.now(timezone.utc)
        if year == now.year:
            end_date = now
            print(f"Note: Using current date as end date for {year}")
        else:
            end_date = datetime(year, 12, 31, 23, 59, 59, tzinfo=timezone.utc)

        from_timestamp = int(start_date.timestamp())
        to_timestamp = int(end_date.timestamp())

        print(f"Fetching listening data for {self.username} in {year}...")
        print(f"Period: {start_date.date()} to {end_date.date()}")

        # Fetch first page to get total pages
        try:
            first_page = self.get_recent_tracks(
                from_timestamp, to_timestamp, page=1)
        except requests.exceptions.HTTPError as e:
            print(f"Error: {e}")
            print("This could be due to:")
            print("  - Invalid API key")
            print("  - Invalid username")
            print("  - Last.fm API issues")
            return None

        if 'recenttracks' not in first_page:
            print("Error: Could not fetch data.  Check your API key and username.")
            return None

        total_tracks = int(first_page['recenttracks']['@attr']['total'])
        total_pages = int(first_page['recenttracks']['@attr']['totalPages'])

        print(f"Total tracks in {year}: {total_tracks}")
        print(f"Total pages to fetch: {total_pages}")

        if total_tracks == 0:
            print("No tracks found for this period!")
            return None

        # Collect all tracks
        all_tracks = []

        # Add tracks from first page
        if 'track' in first_page['recenttracks']:
            tracks = first_page['recenttracks']['track']
            # Handle case where there's only one track (not a list)
            if isinstance(tracks, dict):
                all_tracks.append(tracks)
            else:
                all_tracks.extend(tracks)

        # Fetch remaining pages with better error handling
        for page in range(2, total_pages + 1):
            if page % 10 == 0:
                print(f"Fetching page {page}/{total_pages}...")
            else:
                print(f"Fetching page {page}/{total_pages}...", end='\r')

            retries = 3
            for attempt in range(retries):
                try:
                    data = self.get_recent_tracks(
                        from_timestamp, to_timestamp, page)
                    if 'recenttracks' in data and 'track' in data['recenttracks']:
                        tracks = data['recenttracks']['track']
                        # Handle case where there's only one track (not a list)
                        if isinstance(tracks, dict):
                            all_tracks.append(tracks)
                        else:
                            all_tracks.extend(tracks)
                    break  # Success, exit retry loop

                except requests.exceptions.HTTPError as e:
                    if e.response.status_code == 500:
                        if attempt < retries - 1:
                            print(
                                f"\nServer error on page {page}, retrying (attempt {attempt + 1}/{retries})...")
                            time.sleep(2)  # Wait longer on server errors
                        else:
                            print(
                                f"\nFailed to fetch page {page} after {retries} attempts, skipping...")
                            break
                    else:
                        print(
                            f"\nHTTP Error {e.response.status_code} on page {page}: {e}")
                        break

                except requests.exceptions.RequestException as e:
                    print(f"\nError fetching page {page}: {e}")
                    break

            # Be nice to the API - rate limiting
            time.sleep(0.1)  # Slightly faster

        print(f"\nFetched {len(all_tracks)} tracks successfully!")

        # Calculate listening time and collect stats
        total_seconds = 0
        scrobbled_tracks = 0
        songs_count = {}
        albums_count = {}
        artists_count = {}

        for track in all_tracks:
            # Skip "now playing" tracks
            if isinstance(track, dict) and '@attr' in track and 'nowplaying' in track['@attr']:
                continue

            scrobbled_tracks += 1
            # Use average track length
            total_seconds += avg_track_length

            # Extract track info
            if isinstance(track, dict):
                # Track name and artist
                track_name = track.get('name', 'Unknown')
                artist_name = track.get('artist', {})
                if isinstance(artist_name, dict):
                    artist_name = artist_name.get('#text', 'Unknown')
                else:
                    artist_name = str(artist_name)

                # Album
                album_name = track.get('album', {})
                if isinstance(album_name, dict):
                    album_name = album_name.get('#text', 'Unknown')
                else:
                    album_name = str(album_name)

                # Create song key and count
                song_key = f"{artist_name} - {track_name}"
                songs_count[song_key] = songs_count.get(song_key, 0) + 1

                # Count artists
                artists_count[artist_name] = artists_count.get(
                    artist_name, 0) + 1

                # Count albums
                album_key = f"{artist_name} - {album_name}"
                albums_count[album_key] = albums_count.get(album_key, 0) + 1

        # Calculate statistics
        total_minutes = total_seconds / 60
        total_hours = total_minutes / 60
        total_days = total_hours / 24

        # Calculate days in period for accurate averages
        days_in_period = (end_date - start_date).days + 1

        stats = {
            'year': year,
            'username': self.username,
            'period_start': start_date.date().isoformat(),
            'period_end': end_date.date().isoformat(),
            'days_in_period': days_in_period,
            'total_tracks': scrobbled_tracks,
            'total_seconds': total_seconds,
            'total_minutes': round(total_minutes, 2),
            'total_hours': round(total_hours, 2),
            'total_days': round(total_days, 2),
            'avg_minutes_per_day': round(total_minutes / days_in_period, 2),
            'avg_tracks_per_day': round(scrobbled_tracks / days_in_period, 2),
            'songs': songs_count,
            'albums': albums_count,
            'artists': artists_count,
            'unique_songs': len(songs_count),
            'unique_albums': len(albums_count),
            'unique_artists': len(artists_count)
        }

        return stats

    def get_track_info(self, artist: str, track: str) -> Optional[int]:
        """
        Get actual track duration from Last.fm (for more accurate calculations)

        Args:
            artist: Artist name
            track: Track name

        Returns:
            Track duration in seconds, or None if not found
        """
        params = {
            'method': 'track.getInfo',
            'api_key': self.api_key,
            'artist': artist,
            'track': track,
            'format': 'json'
        }

        try:
            response = requests.get(self.base_url, params=params)
            response.raise_for_status()
            data = response.json()

            if 'track' in data and 'duration' in data['track']:
                # Duration is in milliseconds
                return int(data['track']['duration']) // 1000
        except:
            pass

        return None


def main():
    # Configuration from environment variables
    API_KEY = os.getenv('LASTFM_API_KEY')
    USERNAME = os.getenv('LASTFM_USERNAME')
    YEAR = 2025  # Change to desired year

    if not API_KEY or not USERNAME:
        print("Error: LASTFM_API_KEY and LASTFM_USERNAME must be set in .env file")
        return

    # Create stats fetcher
    stats_fetcher = LastFmStats(API_KEY, USERNAME)

    # Calculate listening time
    stats = stats_fetcher.calculate_listening_time(YEAR)

    if stats:
        print("\n" + "="*60)
        print(f"{'📊 LISTENING STATS FOR ' + str(stats['year']):<60}")
        print("="*60)

        # Listening time
        print(f"\n🎧 You listened to {int(stats['total_minutes'])} minutes.")
        print(f"   That's {stats['total_days']} days. Nice!")

        # Total songs
        print(f"\n🎼 You listened to {stats['total_tracks']} songs this year.")

        # Top songs
        if stats['songs']:
            top_songs = sorted(stats['songs'].items(),
                               key=lambda x: x[1], reverse=True)[:5]
            print("   Your top songs:")
            for i, (song, count) in enumerate(top_songs, 1):
                print(f"   {i}. {song} ({count} plays)")

        # Albums
        print(f"\n💿 You listened to {stats['unique_albums']} albums this year")
        if stats['albums']:
            top_albums = sorted(stats['albums'].items(
            ), key=lambda x: x[1], reverse=True)[:5]
            print("   Your top albums:")
            for i, (album, count) in enumerate(top_albums, 1):
                print(f"   {i}. {album} ({count} plays)")

        # Artists
        print(
            f"\n👤 You listened to {stats['unique_artists']} artists this year")
        if stats['artists']:
            top_artists = sorted(stats['artists'].items(
            ), key=lambda x: x[1], reverse=True)[:5]
            print("   Your top artists:")
            for i, (artist, count) in enumerate(top_artists, 1):
                print(f"   {i}. {artist} ({count} plays)")

        print("\n" + "="*60 + "\n")


if __name__ == "__main__":
    main()
