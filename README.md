# apstra_backup

Python script to backup Apstra configuration via SSH.

## Requirements

- Python 3.10+

## Setup

### 1. Create and activate virtual environment

```bash
python3 -m venv .venv
source .venv/bin/activate        # macOS / Linux
# .venv\Scripts\activate         # Windows
```

### 2. Install dependencies

```bash
pip install -r requirements.txt
```

### 3. Configure environment

```bash
cp .env.example .env
```

Edit `.env` with your Apstra credentials:

```env
APSTRA_HOST=192.168.1.10
APSTRA_USER=admin
APSTRA_PASSWORD=yourpassword
```

### 4. Run manually

```bash
.venv/bin/python apstra_backup.py
```

Backups are saved to the `backups/` directory.

## Crontab (scheduled backup)

Create the log directory first:

```bash
mkdir -p logs
```

Add the cron job (runs daily at midnight):

```bash
crontab -e
```

Paste the following line — replace `/home/xxxx/apstra_backup` with the absolute path to this project:

```
0 0 * * * cd /home/xxxx/apstra_backup && .venv/bin/python apstra_backup.py >> logs/backup.log 2>&1
```

To verify the cron job was added:

```bash
crontab -l
```
