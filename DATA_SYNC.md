# Normify Data Sync Guide (DVC)

Normify uses **[DVC (Data Version Control)](https://dvc.org/)** to manage datasets (raw Bare Law PDFs, scraped JSONs, and processed corpus files) without bloating the Git repository.

---

## 1. How It Works
- Git tracks [`data.dvc`](file:///c:/CODES/codes/Normify/data.dvc), which contains lightweight metadata and content hashes for the `data/` folder.
- The actual binary files and JSON dumps reside in remote cloud storage (e.g. Google Drive, AWS S3, or Dagshub).

---

## 2. Setup For Collaborators

### Step 1: Install Requirements
Ensure `dvc` and `dvc-gdrive` are installed:
```bash
pip install -r requirements.txt
```

### Step 2: Configure Remote Storage (One-time per repo / user)

#### Option A: Google Drive (Default / Free)
1. Create a Google Drive folder (e.g. `Normify-DVC-Storage`) and copy its Folder ID from the URL (`https://drive.google.com/drive/folders/<FOLDER_ID>`).
2. Add the remote in your terminal:
   ```bash
   dvc remote add -d gdrive-remote gdrive://<FOLDER_ID>
   git add .dvc/config
   git commit -m "chore(dvc): configure Google Drive remote"
   git push
   ```

#### Option B: AWS S3
```bash
dvc remote add -d s3-remote s3://<your-bucket-name>/normify-data
```

#### Option C: Dagshub (Free Hosted DVC for GitHub)
Connect the GitHub repo on [dagshub.com](https://dagshub.com) and run:
```bash
dvc remote add -d origin https://dagshub.com/<user>/Normify.dvc
```

---

## 3. Daily Workflow

### Fetching / Pulling Latest Data
Whenever someone updates or adds data, run:
```bash
git pull
dvc pull
```
*(On the first `dvc pull` with Google Drive, a browser window will open to authenticate Google Drive access).*

### Adding / Updating Data
When you scrape new data or add new Bare Law PDFs:
```bash
# 1. Track updated data with DVC
dvc add data

# 2. Push data files to remote storage
dvc push

# 3. Commit and push the updated pointer to Git
git add data.dvc
git commit -m "feat(data): update scraped regulations and bare law dataset"
git push
```
