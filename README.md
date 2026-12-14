# rockday-live

This week's shows at the Sunset Strip clubs (Whisky a Go Go, The Roxy, Viper Room), for the This Day in Rock TV.

- `fetch_shows.py` grabs the listings. A GitHub job runs it every night at 1:15 AM Los Angeles time.
- `shows.json` is the result. The TV downloads it over Wi-Fi and shows a "Live on the Sunset Strip" card when there are shows.
- If a club changes its website, fix `fetch_shows.py` here. The TVs don't need to be reflashed.

This repo is public on purpose: the TV can only download from a public address. It holds nothing but public show listings.
