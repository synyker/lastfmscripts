import requests
import time
from typing import Optional, List, Dict
import re
from dotenv import load_dotenv
import os

# Load environment variables from .env file
load_dotenv()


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

    def get_top_albums(self, limit: int = 500, page: int = 1) -> List[Dict]:
        """
        Fetch top albums for a user

        Args:
            limit: Number of albums to fetch per page (max 50)
            page: Page number for pagination

        Returns:
            List of album dictionaries
        """
        params = {
            'method': 'user.getTopAlbums',
            'user': self.username,
            'api_key': self.api_key,
            'format': 'json',
            'limit': min(limit, 50),  # Last.fm max is 50
            'page': page,
            'period': 'overall'  # Get overall top albums
        }

        response = requests.get(self.base_url, params=params)
        response.raise_for_status()
        return response.json()

    def get_album_info(self, artist: str, album: str) -> Optional[Dict]:
        """
        Get album information including release date

        Args:
            artist: Artist name
            album: Album name

        Returns:
            Dictionary with album info, or None if not found
        """
        params = {
            'method': 'album.getInfo',
            'api_key': self.api_key,
            'artist': artist,
            'album': album,
            'format': 'json'
        }

        try:
            response = requests.get(self.base_url, params=params)
            response.raise_for_status()
            data = response.json()

            if 'album' in data:
                return data['album']
        except requests.exceptions.RequestException as e:
            print(f"Error fetching album info for {artist} - {album}: {e}")

        return None

    def extract_year_from_content(self, content: str) -> Optional[int]:
        """
        Extract year from wiki content text using regex

        Args:
            content: Wiki content text

        Returns:
            Year as integer, or None if not found
        """
        if not content:
            return None

        # Look for patterns like "released on May 25, 2004" or "released in 2004"
        patterns = [
            # "released on May 25, 2004"
            r'released\s+on\s+\w+\s+\d+,\s+(\d{4})',
            r'released\s+in\s+(\d{4})',  # "released in 2004"
            r'released.*?(\d{4})',  # generic "released...YYYY"
            r'released:\s*(\d{4})',  # "released: 2004"
        ]

        for pattern in patterns:
            match = re.search(pattern, content, re.IGNORECASE)
            if match:
                try:
                    year = int(match.group(1))
                    if 1900 <= year <= 2100:  # Sanity check
                        return year
                except (ValueError, IndexError):
                    continue

        return None

    def extract_year(self, date_str: str) -> Optional[int]:
        """
        Extract year from date string (handles various formats)

        Args:
            date_str: Date string (e.g., "1 Jan 1985, 00:00", "1985-01-01")

        Returns:
            Year as integer, or None if parsing fails
        """
        if not date_str:
            return None

        try:
            # Try parsing format like "1 Jan 1985, 00:00"
            if ',' in date_str:
                parts = date_str.split(',')
                date_part = parts[0].strip()
                year_str = date_part.split()[-1]
                return int(year_str)
            # Try parsing ISO format "1985-01-01"
            elif '-' in date_str:
                return int(date_str.split('-')[0])
            # Try just parsing as year
            else:
                return int(date_str.strip())
        except (ValueError, IndexError):
            return None

    def get_album_release_date(self, artist: str, album: str, album_info: Dict) -> Optional[int]:
        """
        Extract album release date from various sources

        Args:
            artist: Artist name
            album: Album name
            album_info: Album info from Last.fm API

        Returns:
            Release year as integer, or None if not found
        """
        # First try: Look for explicit release/date fields
        for field in ['releasedate', 'date']:
            if field in album_info:
                year = self.extract_year(album_info[field])
                if year:
                    return year

        # Second try: Extract from wiki content
        if 'wiki' in album_info:
            wiki = album_info.get('wiki', {})
            content = wiki.get('content', '') or wiki.get('summary', '')
            year = self.extract_year_from_content(content)
            if year:
                return year

        # Last resort: Try wiki published date (less reliable)
        if 'wiki' in album_info:
            wiki = album_info.get('wiki', {})
            published = wiki.get('published', '')
            year = self.extract_year(published)
            if year:
                return year

        return None

    def fetch_albums_before_year(self, target_year: int = 1990, debug: bool = False, debug_limit: int = 10, max_pages: int = None) -> List[Dict]:
        """
        Fetch all top albums and filter for those released before target year

        Args:
            target_year: Only include albums released before this year (default: 1990)
            debug: Enable debug logging for first N albums
            debug_limit: Number of albums to debug (default: 10)
            max_pages: Maximum number of pages to fetch (None = all pages)

        Returns:
            List of albums released before target year, sorted alphabetically
        """
        print(f"Fetching top albums for {self.username}...")

        albums_before_year = []
        page = 1
        processed = 0
        found_before_year = 0
        debug_count = 0

        while True:
            print(f"Fetching page {page}...", end=' ', flush=True)

            try:
                data = self.get_top_albums(limit=50, page=page)
            except requests.exceptions.HTTPError as e:
                print(f"Error fetching page {page}: {e}")
                break
            except requests.exceptions.RequestException as e:
                print(f"Network error on page {page}: {e}")
                break

            if 'topalbums' not in data or 'album' not in data['topalbums']:
                break

            albums = data['topalbums']['album']
            if isinstance(albums, dict):
                albums = [albums]

            if not albums:
                break

            page_found = 0
            for album in albums:
                processed += 1
                artist_name = album.get('artist', {})
                if isinstance(artist_name, dict):
                    artist_name = artist_name.get('name', 'Unknown')

                album_name = album.get('name', 'Unknown')
                playcount = album.get('playcount', '0')

                # Get album info to find release date
                try:
                    album_info = self.get_album_info(artist_name, album_name)
                except Exception as e:
                    if debug:
                        print(
                            f"\nError fetching album info for {artist_name} - {album_name}: {e}")
                    album_info = None

                time.sleep(0.2)  # Rate limiting

                if album_info:
                    # Get release date from various sources
                    year = self.get_album_release_date(
                        artist_name, album_name, album_info)

                    # Debug: Log raw data and parsing
                    if debug and debug_count < debug_limit:
                        debug_count += 1
                        print(f"\n--- DEBUG ALBUM {debug_count} ---")
                        print(f"Artist: {artist_name}")
                        print(f"Album: {album_name}")
                        print(f"Extracted year: {year}")
                        print(
                            f"Is before {target_year}: {year and year < target_year}")
                        print("---")

                    if year and year < target_year:
                        found_before_year += 1
                        page_found += 1
                        albums_before_year.append({
                            'artist': artist_name,
                            'album': album_name,
                            'year': year,
                            'playcount': int(playcount)
                        })

            print(f"({len(albums)} albums, {page_found} found before {target_year})")

            # Check if there are more pages
            total_pages = int(data['topalbums']['@attr'].get('totalPages', 0))
            if page >= total_pages or (max_pages and page >= max_pages):
                break

            page += 1

        print(
            f"\nProcessed {processed} albums total, found {found_before_year} released before {target_year}")

        # Sort by artist name, then album name
        albums_before_year.sort(key=lambda x: (
            x['artist'].lower(), x['album'].lower()))

        return albums_before_year

    def print_results(self, albums: List[Dict], target_year: int = 1990):
        """
        Print albums in formatted output

        Args:
            albums: List of albums to print
            target_year: The target year for context
        """
        if not albums:
            print(f"\nNo albums found released before {target_year}")
            return

        print("\n" + "="*80)
        print(
            f"Albums Released Before {target_year} from {self.username}'s Top Albums")
        print("="*80)
        print(f"{'Artist':<30} {'Album':<35} {'Year':<6} {'Plays':<6}")
        print("-"*80)

        for album in albums:
            artist = album['artist'][:29]
            album_name = album['album'][:34]
            year = str(album['year'])
            plays = str(album['playcount'])

            print(f"{artist:<30} {album_name:<35} {year:<6} {plays:<6}")

        print("="*80)
        print(f"Total: {len(albums)} albums")
        print("="*80 + "\n")

    def save_to_file(self, albums: List[Dict], filename: str = "albums_before_1990.txt"):
        """
        Save results to a text file

        Args:
            albums: List of albums to save
            filename: Output filename
        """
        with open(filename, 'w') as f:
            f.write("Artist - Album\n")
            f.write("=" * 80 + "\n\n")

            for album in albums:
                f.write(
                    f"{album['artist']} - {album['album']} ({album['year']})\n")

        print(f"Results saved to {filename}")


def main():
    # Configuration from environment variables
    API_KEY = os.getenv('LASTFM_API_KEY')
    USERNAME = os.getenv('LASTFM_USERNAME')
    TARGET_YEAR = 1990

    if not API_KEY or not USERNAME:
        print("Error: LASTFM_API_KEY and LASTFM_USERNAME must be set in .env file")
        return

    # Create fetcher
    fetcher = LastFmAlbumFetcher(API_KEY, USERNAME)

    # Fetch albums before target year (debug disabled for full run)
    albums = fetcher.fetch_albums_before_year(TARGET_YEAR, debug=False)

    # Print results
    fetcher.print_results(albums, TARGET_YEAR)

    # Save to file
    fetcher.save_to_file(albums, "albums_before_1990.txt")


if __name__ == "__main__":
    main()
