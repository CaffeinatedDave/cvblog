# Letter Loom service

The Hugo page defaults to Daily. Practice and existing shared links work without the service. Deploy this directory independently if you want Daily to be available on the published site.

## Preview locally

Run the service from the repository root in one terminal.

```sh
make -C services/letterloom package
DAILY_SEED=letterloom-local-preview-seed-only python3 services/letterloom/preview.py
```

Run Hugo in another terminal.

```sh
HUGO_PARAMS_LETTERLOOMDAILYURL=http://127.0.0.1:8765/ hugo server
```

Open `/one-offs/letterloom/`. The preview keeps player identities and scores in memory for the lifetime of the preview process. Run the packaged service tests with `make -C services/letterloom test`.

## Deploy independently to AWS

Use a current AWS SAM CLI and an AWS account with deployment access. Set `LETTERLOOM_DAILY_SEED` in your shell to a stable, randomly generated value of at least 32 characters. Keep the original value for future deployments so the mapping from dates to racks stays stable. Use the actual site origin for `SiteOrigin`, including the scheme and with no trailing slash.

```sh
cd services/letterloom
make package
sam deploy --template-file template.yaml --stack-name letterloom-daily \
  --region eu-west-2 --resolve-s3 --capabilities CAPABILITY_IAM \
  --parameter-overrides "DailySeed=${LETTERLOOM_DAILY_SEED}" "SiteOrigin=https://caffeinateddave.com"
```

Set `params.letterloomdailyurl` in `hugo.toml` to the `DailyURL` stack output and run Publish site. A non-empty GitHub repository Actions variable `LETTERLOOM_DAILY_URL` overrides that setting. Other Hugo hosts can use `HUGO_PARAMS_LETTERLOOMDAILYURL` at build time. The Pages workflow only builds and publishes Hugo. It has no AWS credentials or deployment step.

The template gives the Lambda function a public URL and creates on-demand DynamoDB tables for identities, scores and submission history. Redeploy the existing stack to add the attempts table at the same URL. See [SAM function URL configuration](https://docs.aws.amazon.com/serverless-application-model/latest/developerguide/sam-property-function-functionurlconfig.html) and [SAM deployment options](https://docs.aws.amazon.com/serverless-application-model/latest/developerguide/sam-cli-command-reference-sam-deploy.html).

## Daily contract

A GET returns the London date, the rack token, the next reset and the server time. The service uses the London date at request time, including BST. It selects the original letters and bonus positions together. Packaging produces an ordered rack seed catalogue from ENABLE. The rack endpoint reads that small file directly, and score validation reads the bundled dictionary. Update the selection seed, algorithm or dictionary at a daily boundary if the current rack must remain stable across a deployment.

| Field | Value |
| --- | --- |
| `date` | Puzzle identifier in `YYYY-MM-DD` format |
| `rack` | URL-safe Base64 for ten uppercase letters followed by ten slot multipliers |
| `endsAt` | ISO 8601 timestamp for the next UK midnight |
| `serverTime` | ISO 8601 timestamp used to calculate the time until reset |

Daily results omit the solution word and show the local score percentile, the proportion of words found and the score distribution. The browser saves found words locally for the current daily date and rack and revalidates them on reload. A successful submission shows the daily top five, your rank and the number of players who have submitted.

## Player identities

The browser creates and saves a private credential when it first opens Daily. On a logged load Lambda registers it, picks a display name such as `Bright Otter 4281` if needed, and adds the player to the daily leaderboard with an initial score of zero. DynamoDB conditionally reserves the display name and records the player under a hash of the token in one transaction. Retrying registration with the same token returns the same name. The browser saves it locally and uses the same credential for future submissions. If the browser had to fall back to a read-only rack load, the first Submit can still register the player with `POST /players`.

Score writes look up the token hash and use the display name from the record. A display name is public and has no authority to update a score. An unauthenticated browser can register a fresh identity. Clearing local data or switching devices starts a new identity.

## Score submission

`POST /scores` accepts the player bearer token and JSON with `date`, `rack` and `words` (an array of uppercase words). It accepts scores for the current UK date and rack. Lambda validates every distinct word against the packaged ENABLE list and tile counts, then scores it using the slot bonuses. It caches the scored answer set by rack in each warm Lambda instance. The response includes the player's saved count and best score, the total possible words, their rank, the count of players ahead, the top five and the number of players that day. Top entries expose the display name, best score and word count, plus an indicator for the submitting player.

Each Lambda invocation has a five-second limit. The browser shows up to two automatic retries for transient registration or score submission failures. It reuses the same credential and submission data. A rejected score or an expired rack ends the retry sequence.

DynamoDB stores one score per player and UK date, plus one leaderboard item for each date. The leaderboard item stores the top five and sparse counts grouped by best score, then by exact word count. It stores only combinations that players occupy. An improved submission merges validated words with the player's saved words, moves their histogram entry, and updates the top five in the same DynamoDB transaction as the player record. Unchanged submissions log the new attempt and return the standings without updating their score or the leaderboard. The first submission on a date or after a ranking format upgrade rebuilds the leaderboard if needed from the existing scores for that rack.

Ranks use best word score first and number of words found second. Within one rack, word count and completion percentage give the same ordering. A player's rank is one plus the number of players with a higher best score or with the same best score and more words. Players who match on both measures share a rank, and display names determine which five rows to show when a tie crosses the cutoff. A valid submitted word could still have been found by a solver. The endpoint checks eligibility and scoring.

## Submission history and past standings

Each daily load, including a refresh, uses `POST /loads` with a load ID and the browser credential. It records a `load` event and returns the daily rack in the same request. A player's first load for that UK date adds the initial zero score, updates the leaderboard and logs the load in one transaction. Refreshes preserve any existing score. If load logging or browser storage is unavailable, the page can still fetch the rack from `GET /` and join the leaderboard on a later successful load or Submit.

Each daily Submit sends an attempt ID. The service records a `submit` event with the number of distinct validated words, including submits that leave the saved score unchanged. Both types use the server's UTC receipt timestamp and the UK puzzle date. Retrying with the same ID preserves the original timestamp. Load and submission events share the same player key. The browser sends no elapsed timer, and timestamps have no effect on score eligibility or rank.

- **Full scoreboard for a UK date.** In the DynamoDB table from the `ScoresTable` stack output, query `date = YYYY-MM-DD` with the sort key `player` beginning with `player#`. This returns one cumulative result per player, including players outside the top five. Follow pagination, then sort by `bestScore` descending, `wordsFound` descending and `displayName` ascending. Exact score-and-count ties share a rank. Get the `player = leaderboard` item for that same date for the archived `possibleWords` denominator. For older days that lack it, use the rack and its original dictionary to recover the denominator.
- **One player's loads and submissions over a range of UK dates.** In the table from `AttemptsTable`, query the `player` partition using the same opaque key as the player's score records. Restrict the `attemptKey` sort key with `BETWEEN YYYY-MM-DD# AND YYYY-MM-DD#~`, using the first and last dates respectively. Follow pagination and sort by `receivedAt`. Load keys contain `#load#`, while submission keys remain `date#UUID`. Older rows without an event type are submissions.

Midnight starts a new score partition and a new browser round. Prior scores and attempt records remain in their tables. The same browser identity links the player across dates.

The leaderboard modal uses `GET /leaderboard?date=YYYY-MM-DD` for one UK date at a time, from 30 December 2026 through the current UK date. It opens on yesterday when that date is in range. The response includes up to 100 ranked rows and the requesting player's row when their bearer credential matches a score outside those rows. It returns display names, points, word counts and ranks.
