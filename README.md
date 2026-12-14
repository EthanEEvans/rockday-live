# rockday-live

This week's shows at Dad's rock clubs: Whisky a Go Go, The Roxy and Viper Room (Sunset Strip) and Dingbatz (Clifton, NJ), for the This Day in Rock TV.

- `fetch_shows.py` grabs the listings. A GitHub job runs it every night at 1:15 AM Los Angeles time.
- `shows.json` is the result. The TV downloads it over Wi-Fi and shows a "Live this week" card when there are shows.
- If a club changes its website, fix `fetch_shows.py` here. The TVs don't need to be reflashed.

This repo is public on purpose: the TV can only download from a public address. It holds nothing but public show listings.
