# Microsoft Job Alert

Checks Microsoft Careers every 15 minutes and sends a push notification to your phone for every new posting. It runs free on GitHub Actions, so your laptop doesn't need to be on.

## Setup (about 15 minutes)

### Step 1: Install ntfy on your phone
1. Install the **ntfy** app (iOS App Store or Google Play). It's free, no account needed.
2. Tap **+** and subscribe to a topic. Pick a long, random name nobody could guess, e.g. `tapan-msft-jobs-8k3x92q`. Anyone who knows the topic name can read it, so don't use something obvious.

### Step 2: Create the GitHub repo
1. Sign in at github.com and click **New repository**. Name it e.g. `msft-job-alert`.
2. Choose **Public** (recommended: Actions minutes are unlimited for public repos; the only thing visible is a list of Microsoft job IDs). See "Private repo" below if you prefer private.
3. Upload all files from this folder, keeping the structure:
   ```
   monitor.py
   requirements.txt
   README.md
   .github/workflows/job-alert.yml
   ```
   Tip: the `.github` folder is hidden on Mac/Windows. Easiest path is "Add file → Create new file" on GitHub, type `.github/workflows/job-alert.yml` as the name, and paste the contents.

### Step 3: Add your ntfy topic as a secret
Repo → **Settings → Secrets and variables → Actions → New repository secret**
- Name: `NTFY_TOPIC`
- Value: your topic name from Step 1

### Step 4: Allow the workflow to save its progress
Repo → **Settings → Actions → General → Workflow permissions** → select **Read and write permissions** → Save.

### Step 5: Start it
Repo → **Actions** tab → enable workflows if asked → click **Microsoft job alert** → **Run workflow**.

The first run records every job currently posted (so you aren't flooded with hundreds of old ones) and sends you a "Microsoft job alert is live" push. From then on, you get one push per new posting. Tap it to open the job.

## Optional: filter by job title
Getting every Microsoft job in the US can mean dozens of pushes a day (sales, datacenter technicians, etc.). To narrow it down:

Repo → **Settings → Secrets and variables → Actions → Variables tab → New repository variable**
- Name: `TITLE_KEYWORDS`
- Value: e.g. `data scientist,data analyst,machine learning,applied scientist,software engineer,data engineer`

Delete the variable to go back to alerting on everything.

## Testing locally (optional)
```bash
pip install requests
NTFY_TOPIC=your-topic python monitor.py --test   # sends a test push
NTFY_TOPIC=your-topic python monitor.py          # real check
```

## Things to know
- **"Every 15 minutes" isn't guaranteed.** GitHub delays scheduled runs when it's busy, sometimes by much longer, and occasionally skips them. For tighter timing, run the script on your own computer with cron every 10–15 minutes (it works the same way locally).
- **Don't go below 10–15 minutes.** The careers API rate-limits heavy traffic. The script backs off automatically if that happens and simply tries again on the next run.
- **Private repo:** free accounts get a monthly limit of Actions minutes for private repos, and checking every 15 minutes can exceed it. If you go private, change the cron line in `job-alert.yml` to `"*/30 * * * *"` and check your usage under Settings → Billing.
- **If alerts stop:** open the Actions tab and look at the latest run's log. If it fails on the API call, Microsoft probably changed its careers site; the endpoint lives at the top of `monitor.py`.
- **Too many alerts at once:** the script sends at most 20 per run, then one "+N more" summary.
