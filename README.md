# x-rss

RSS server for X user timelines and recent search.

## Run

### Local

```bash
export X_BEARER_TOKEN=...
uv run uvicorn app.main:app
```

`DATABASE_PATH` sets the SQLite file. The default is `x-rss.sqlite` in the working directory.

### Docker

```bash
export X_BEARER_TOKEN=...
docker compose up --build
```

The server listens on port 8000. SQLite is stored in the `x-rss` volume at `/data/x-rss.sqlite`.

## Feeds

- `GET /timelines/{username}`
- `GET /timelines/{username}?exclude_replies=true&exclude_retweets=true`
- `GET /searches?query={query}`

## Request

An invalid path or query returns 422 and does not run this sequence.

```mermaid
sequenceDiagram
    autonumber
    participant C as Client
    participant R as route
    participant F as FeedService
    participant D as SQLite
    participant A as X API
    participant X as x.com

    C->>R: GET /timelines/username or GET /searches
    R->>F: rss(TimelineFeed or SearchFeed)
    Note over F: Wait until the same feed finishes
    F->>D: Get or create the feeds row

    alt TimelineFeed and user_id is not stored
        F->>X: GET /username
        X-->>F: user_id from HTML
        F->>D: Save username and user_id
    end

    alt since_id is stored
        F->>A: At most 100 posts newer than since_id
    else First fetch
        F->>A: At most 100 newest posts from the last 7 days
    end
    A-->>F: Posts

    opt A repost or quote is present
        F->>A: Original text and images
        A-->>F: Original posts
    end

    loop Link posts whose username is not stored
        F->>X: GET /i/status/post_id
        X-->>F: username from the 307 Location
    end
    F->>D: Save usernames and posts, and update since_id when a newer id exists
    F->>D: Read stored posts, newest first
    F->>F: Keep the last 3 days or the newest 20 posts
    F->>D: Delete the other posts
    F-->>R: RSS
    R-->>C: 200 application/rss+xml
```

A profile failure returns an error even when stored posts exist. A failed status redirect leaves that post's username empty, and the refresh continues.

```mermaid
sequenceDiagram
    participant C as Client
    participant R as route
    participant F as FeedService
    participant D as SQLite

    F->>F: Refresh
    alt ProfileNotFound
        R-->>C: 404
    else ProfileUnavailable
        R-->>C: 502
    else Another failure and no stored posts
        R-->>C: 502
    else Another failure and stored posts exist
        F->>D: Read stored posts
        F-->>R: RSS for the stored range
        R-->>C: 200
    end
```
