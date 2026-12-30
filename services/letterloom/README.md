# Letter Loom daily rack

The Hugo page defaults to Daily. Practice and existing shared links work without the service. Deploy this directory independently if you want Daily to be available on the published site.

## Preview locally

Run the service from the repository root in one terminal.

```sh
DAILY_SEED=letterloom-local-preview-seed-only python3 services/letterloom/preview.py
```

Run Hugo in another terminal.

```sh
HUGO_PARAMS_LETTERLOOMDAILYURL=http://127.0.0.1:8765/ hugo server
```

Open `/one-offs/letterloom/`. Run the packaged service tests with `make -C services/letterloom test`.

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

The template creates a Lambda function with a read-only public function URL. See [SAM function URL configuration](https://docs.aws.amazon.com/serverless-application-model/latest/developerguide/sam-property-function-functionurlconfig.html) and [SAM deployment options](https://docs.aws.amazon.com/serverless-application-model/latest/developerguide/sam-cli-command-reference-sam-deploy.html).

## Daily contract

A GET returns the London date, the rack token, the next reset and the server time. The service uses the London date at request time, including BST. It selects the original letters and bonus positions together. The deployment package includes a copy of the existing ENABLE list. Update the selection seed, algorithm or dictionary at a daily boundary if the current rack must remain stable across a deployment.

| Field | Value |
| --- | --- |
| `date` | Puzzle identifier in `YYYY-MM-DD` format |
| `rack` | URL-safe Base64 for ten uppercase letters followed by ten slot multipliers |
| `endsAt` | ISO 8601 timestamp for the next UK midnight |
| `serverTime` | ISO 8601 timestamp used to calculate the time until reset |

Scoring is client-side. Daily results omit the solution word and show score percentile, the proportion of words found and the score distribution. The browser saves found words locally for the current daily date and rack. On reload it checks each word against the rack and dictionary and recalculates scores. The scoreboard is a mock-up. When real submissions are added, the server can validate submitted words against that day's rack before saving a score.
