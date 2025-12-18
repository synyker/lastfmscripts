import requests
from urllib.parse import quote
import time
from bs4 import BeautifulSoup
from typing import Dict, List, Tuple
from difflib import SequenceMatcher


def fuzzy_match(s1: str, s2: str, threshold: float = 0.6) -> bool:
    """
    Fuzzy match two strings with a similarity threshold

    Args:
        s1: First string
        s2: Second string
        threshold: Similarity threshold (0-1)

    Returns:
        True if strings match above threshold
    """
    s1_lower = s1.lower().strip()
    s2_lower = s2.lower().strip()

    # Exact match
    if s1_lower == s2_lower:
        return True

    # Check if one contains the other (for edition info like "(2009 Edition)")
    if s1_lower in s2_lower or s2_lower in s1_lower:
        return True

    # Check if main words match (remove edition info in parentheses)
    s1_main = s1_lower.split('(')[0].strip()
    s2_main = s2_lower.split('(')[0].strip()

    if s1_main == s2_main:
        return True

    # Fuzzy string matching
    ratio = SequenceMatcher(None, s1_main, s2_main).ratio()
    return ratio >= threshold


class HelsinkaLibrarySearcher:
    def __init__(self):
        """Initialize Helsinki library searcher"""
        self.base_url = "https://helmet.finna.fi/Search/Results"
        self.session = requests.Session()
        self.session.headers.update({
            'User-Agent': 'Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/91.0.4472.124 Safari/537.36',
            'Accept': 'text/html,application/xhtml+xml,application/xml;q=0.9,image/webp,*/*;q=0.8',
            'Accept-Language': 'en-US,en;q=0.5',
            'DNT': '1',
            'Connection': 'keep-alive',
            'Upgrade-Insecure-Requests': '1'
        })

    def search_artist(self, artist: str) -> Dict:
        """
        Search for all albums by an artist in Helsinki libraries

        Args:
            artist: Artist name

        Returns:
            Dictionary with albums found for this artist
        """
        # Use exact artist match with double quotes
        params = {
            'filter[]': '~format:"1/Sound/CD/"',  # Only CD format
            'lookfor': f'"{artist}"',  # Exact artist match with quotes
            'type': 'Author',
            'limit': 100
        }

        try:
            response = self.session.get(
                self.base_url,
                params=params,
                timeout=10
            )
            response.raise_for_status()

            # Parse the HTML response
            soup = BeautifulSoup(response.content, 'html.parser')

            # Find the record-list search-results-solr div
            record_list = soup.find(
                'div', class_=['record-list', 'search-results-solr'])

            albums = []

            if record_list:
                # Loop through divs with result IDs (result0, result1, etc.)
                result_items = record_list.find_all('div', class_='result')

                for item in result_items:
                    # Check if this result div has an id like result0, result1, etc
                    item_id = item.get('id', '')
                    if not item_id.startswith('result'):
                        continue

                    # Look for the first span with class authority-label
                    authority_label = item.find(
                        'span', class_='authority-label')

                    # If found and it contains the artist name, get the album name
                    if authority_label:
                        authority_text = authority_label.text.strip()
                        if artist.lower() in authority_text.lower():
                            # Get the album name from h2.search-title a
                            title_elem = item.find('h2', class_='search-title')
                            if title_elem:
                                title_link = title_elem.find('a')
                                if title_link:
                                    album_name = title_link.text.strip()
                                    # Remove Finnish text "Näytä tarkat tiedot" from title
                                    album_name = album_name.replace(
                                        ' Näytä tarkat tiedot', '').strip()

                                    # Extract link
                                    link = None
                                    if title_link.has_attr('href'):
                                        link = title_link['href']
                                        if not link.startswith('http'):
                                            link = 'https://helmet.finna.fi' + link

                                    albums.append({
                                        'title': album_name,
                                        'link': link
                                    })

            return {
                'artist': artist,
                'albums': albums,
                'count': len(albums)
            }

        except Exception as e:
            return {
                'artist': artist,
                'albums': [],
                'error': str(e),
                'count': 0
            }


def parse_missing_albums(filename: str) -> List[Tuple[str, str, int]]:
    """
    Parse missing_albums.txt and extract artist, album, and play count

    Args:
        filename: Path to missing_albums.txt

    Returns:
        List of tuples (artist, album, plays)
    """
    albums = []

    try:
        with open(filename, 'r', encoding='utf-8') as f:
            for line in f:
                line = line.strip()
                if not line or line.startswith('#') or line.startswith('=') or line.startswith('MISSING') or line.startswith('Total'):
                    continue

                # Remove leading number and dot (e.g., "1. " or "123. ")
                # Match pattern like "1. " at the start
                import re
                line = re.sub(r'^\d+\.\s+', '', line)

                # Format is "Artist - Album (plays)"
                # Split by the last occurrence of " (" to get plays
                if ' (' not in line:
                    continue

                album_part, plays_part = line.rsplit(' (', 1)
                plays_str = plays_part.rstrip(')')

                try:
                    plays = int(plays_str.split()[0])  # Get just the number
                except ValueError:
                    plays = 0

                # Split artist and album by " - "
                if ' - ' in album_part:
                    artist, album = album_part.split(' - ', 1)
                    albums.append((artist.strip(), album.strip(), plays))

    except FileNotFoundError:
        print(f"Error: {filename} not found")
        return []

    return albums


def main():
    print("="*80)
    print("Helsinki Library Search - Missing Albums")
    print("="*80)

    # Parse missing albums
    print("\n📚 Reading missing albums from missing_albums.txt...")
    all_albums = parse_missing_albums('missing_albums.txt')

    if not all_albums:
        print("No albums found in missing_albums.txt")
        return

    print(f"Found {len(all_albums)} missing albums total")

    # Filter to albums with 10+ plays
    albums = [a for a in all_albums if a[2] >= 10]
    print(f"Filtering to albums with 10+ plays: {len(albums)} albums")

    # Get unique artists
    unique_artists = list(set(a[0] for a in albums))
    print(f"Searching {len(unique_artists)} unique artists...")

    # Search for albums by artist
    searcher = HelsinkaLibrarySearcher()
    artist_albums_map = {}

    print(f"\n🔍 Searching Helsinki libraries...")

    for idx, artist in enumerate(unique_artists, 1):
        print(
            f"Searching {idx}/{len(unique_artists)}: {artist}...", end='\r', flush=True)

        result = searcher.search_artist(artist)

        if result['albums']:
            artist_albums_map[artist] = result['albums']

        # Rate limiting
        time.sleep(0.3)

        if (idx) % 50 == 0:
            print(
                f"Progress: {idx}/{len(unique_artists)} artists searched", flush=True)

    print(f"\n{'':80}")

    # Match found albums with missing albums list
    print("\n" + "="*80)
    print("💾 Matching found albums with missing albums list...")

    found_albums = []

    # Build a map of library albums for fuzzy matching
    for artist, albums_list in artist_albums_map.items():
        for lib_album in albums_list:
            # Find matching album in our missing albums list
            for missing_artist, missing_album, plays in albums:
                if artist.lower() == missing_artist.lower():
                    # Check if albums match (exact or fuzzy)
                    if fuzzy_match(missing_album, lib_album['title'], threshold=0.6):
                        found_albums.append({
                            'artist': missing_artist,
                            'album': missing_album,
                            'plays': plays,
                            'link': lib_album['link']
                        })
                        break

    # Sort by plays
    found_albums.sort(key=lambda x: x['plays'], reverse=True)

    # Write found albums to file
    with open('found_in_libraries.txt', 'w', encoding='utf-8') as f:
        for result in found_albums:
            f.write(
                f"{result['artist']} - {result['album']} ({result['plays']} plays) | {result['link']}\n")

    # Write library albums by artist for reference
    with open('library_albums_by_artist.txt', 'w', encoding='utf-8') as f:
        for artist in sorted(artist_albums_map.keys()):
            albums_list = artist_albums_map[artist]
            f.write(f"{artist}:\n")
            for album in albums_list:
                f.write(f"  - {album['title']}\n")
            f.write("\n")

    print(f"✓ Results written to:")
    print(f"  - found_in_libraries.txt ({len(found_albums)} albums)")
    print(f"  - library_albums_by_artist.txt")

    # Display results
    print("\n" + "="*80)
    print("📊 RESULTS")
    print("="*80)
    print(f"Total unique artists searched: {len(unique_artists)}")
    print(f"Artists found in libraries: {len(artist_albums_map)}")
    print(f"Missing albums matched in libraries: {len(found_albums)}")

    total_albums_in_libs = sum(len(albums_list)
                               for albums_list in artist_albums_map.values())
    print(f"Total albums found in libraries: {total_albums_in_libs}")

    if found_albums:
        print(f"\n✓ Missing Albums Found in Libraries (Top 50):")
        print("-" * 80)

        for i, result in enumerate(found_albums[:50], 1):
            print(
                f"{i}. {result['artist']} - {result['album']} ({result['plays']} plays)")
            print(f"   {result['link']}")

        if len(found_albums) > 50:
            print(
                f"... and {len(found_albums) - 50} more albums available in libraries")

    print("\n" + "="*80 + "\n")


if __name__ == "__main__":
    main()
