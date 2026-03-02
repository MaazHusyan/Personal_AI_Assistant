# AI Employee - Autonomous AI Assistant

> **Autonomous AI Assistant with Gmail + File Monitoring**
> Reads emails, processes files, manages tasks, and sends emails (with approval)

---

## 🚀 Quick Start

### Prerequisites

- Python 3.12+
- [uv](https://docs.astral.sh/uv/) package manager
- Gmail account (for email integration)
- Qwen AI (local via Ollama or API)

### Installation

```bash
# Clone the repository
git clone https://github.com/YOUR_USERNAME/Personal_AI_Assistant.git
cd Personal_AI_Assistant

# Install dependencies
uv sync
```

### Configuration

**1. Set up Gmail:**

- Enable IMAP in Gmail settings
- Generate an [App Password](https://myaccount.google.com/apppasswords)
- Or use OAuth2 with `credentials.json` (see Gmail Setup section)

**2. Configure AI:**

```bash
# For local Ollama (recommended)
export QWEN_API_URL="http://localhost:11434"
export QWEN_MODEL="qwen2.5:7b"

# Or use API-based inference
export QWEN_API_URL="https://your-api-provider.com"
export QWEN_API_KEY="your-api-key"
```

### Start AI Employee

```bash
# With Gmail (IMAP mode)
uv run ai-employee \
  --gmail \
  --email "your-email@gmail.com" \
  --app-password "your-app-password" \
  --watch-dir ~/Desktop/MyWorkFolder

# With Gmail (OAuth2 mode)
uv run ai-employee \
  --gmail \
  --gmail-oauth \
  --credentials credentials.json \
  --watch-dir ~/Desktop/MyWorkFolder

# File-only mode (no Gmail)
uv run ai-employee --watch-dir ~/Desktop/MyWorkFolder
```

### Stop AI Employee

```bash
pkill -f ai-employee
```

---

## 📋 What It Does

| Capability | Description |
|------------|-------------|
| 📧 **Read Gmail** | Monitors inbox every 60 seconds |
| 📁 **Watch Files** | Detects new files in watched directory |
| 🧠 **Classify** | Uses Qwen AI to categorize content |
| 📤 **Send Email** | Sends emails (requires approval) |
| ✅ **Approval Workflow** | Human-in-the-Loop for sensitive actions |
| 📊 **Weekly Briefings** | Auto-generates CEO reports |

---

## 🏗️ Architecture

```
┌─────────────────────────────────────────────────────────────┐
│                    INPUT LAYER (Watchers)                    │
│  ┌─────────────┐  ┌──────────────────┐                      │
│  │Gmail Watcher│  │File Watcher      │                      │
│  │every 60s    │  │event-driven      │                      │
│  └──────┬──────┘  └────────┬─────────┘                      │
│         └──────────────────┴─────────────────────────────────┘
│                            │
└────────────────────────────┼─────────────────────────────────┘
                             ▼
┌─────────────────────────────────────────────────────────────┐
│                   STORAGE LAYER (Vault)                      │
│  /Inbox           → Raw inputs                               │
│  /Needs_Action    → Requires decisions                       │
│  /Done            → Completed tasks                          │
│  /Pending_Approval → Awaiting human approval                 │
│  /Approved        → Approved, ready to execute               │
│  /Rejected        → Rejected actions                         │
│  /Active_Tasks    → Tasks being processed                    │
│  /Business_Handovers → Weekly briefings                      │
└─────────────────────────────────────────────────────────────┘
                             │
                             ▼
┌─────────────────────────────────────────────────────────────┐
│                  PROCESSING LAYER (Skills)                   │
│  • Email_Triage_Skill         - Classify emails             │
│  • Document_Summarization     - Summarize docs              │
│  • Task_Classification        - Route tasks                 │
│  • Email_Send_Skill           - Send emails (HITL)          │
└─────────────────────────────────────────────────────────────┘
```

---

## 📁 File Routing (Automatic)

Files are routed based on keywords:

| Keywords Found | Routes To | Example |
|----------------|-----------|---------|
| `TODO`, `action`, `urgent` | `/Needs_Action/` | Task lists |
| `completed`, `finished` | `/Done/` | Receipts |
| (none) | `/Inbox/` | General notes |

---

## 📧 Gmail Integration

### Reading Emails

- ✅ Monitors every 60 seconds
- ✅ Creates markdown files in `/Inbox/`
- ✅ Auto-classifies with Qwen AI
- ✅ High priority → `/Needs_Action/`

### Sending Emails (HITL - Human in the Loop)

**All outgoing emails require approval:**

```
1. AI creates request → /Pending_Approval/SEND_EMAIL_*.md
2. Review in Obsidian
3. Move to /Approved folder
4. AI sends within 60 seconds
```

**Send an Email:**

```bash
# Create approval request
cat > ObsidianVault/Pending_Approval/SEND_TEST.md << 'EOF'
---
type: approval_request
action_type: send_email
---

# Send Email

**To**: recipient@example.com
**Subject**: Test Email

## Body

Dear Recipient,

This is a test email from AI Employee.

Best regards,
Your Name
EOF

# Approve by moving file
mv ObsidianVault/Pending_Approval/SEND_TEST.md \
   ObsidianVault/Approved/

# Check logs
tail -f /tmp/ai_employee.log
```

---

## 🧪 Testing

### Test File Watching

```bash
# Drop a test file
echo "TODO: Review this document" > ~/Desktop/MyWorkFolder/test.txt

# Wait 5 seconds, check result
ls -lt ObsidianVault/Needs_Action/

# View processed file
cat ObsidianVault/Needs_Action/FILE_*.md | head -30
```

### Test Email Receiving

```bash
# Send yourself an email
# Wait 60 seconds, check vault
ls -lt ObsidianVault/Inbox/
```

### Run Unit Tests

```bash
uv run pytest tests/ -v
```

**Expected:** 81 tests pass

---

## 📊 Weekly Briefings

Auto-generated weekly CEO briefings:

```python
from agent_skills.core import BusinessHandover

handover = BusinessHandover(vault_path="ObsidianVault")
briefing = handover.generate_and_save()
```

**Contains:**
- Revenue summary
- Tasks completed
- Bottlenecks identified
- Proactive suggestions

**Location:** `ObsidianVault/Business_Handovers/Weekly_Briefing_*.md`

---

## 🛠️ Configuration

### Environment Variables

```bash
# Qwen AI Configuration
export QWEN_API_URL="http://localhost:11434"  # Ollama
export QWEN_MODEL="qwen2.5:7b"

# Optional: API-based inference
export QWEN_API_KEY="your-api-key"
```

### Gmail Setup

**Option 1: IMAP (Simpler)**

1. Enable IMAP in Gmail settings
2. Generate an [App Password](https://myaccount.google.com/apppasswords)
3. Run with:
   ```bash
   uv run ai-employee --gmail --email "you@gmail.com" --app-password "your-app-password"
   ```

**Option 2: OAuth2 (More Secure)**

1. Go to [Google Cloud Console](https://console.cloud.google.com/)
2. Create a new project
3. Enable Gmail API
4. Create OAuth2 credentials
5. Download `credentials.json`
6. Run with:
   ```bash
   uv run ai-employee --gmail --gmail-oauth --credentials credentials.json
   ```

---

## 📂 Project Structure

```
Personal_AI_Assistant/
├── ObsidianVault/              # Knowledge base
│   ├── Inbox/                  # Raw inputs
│   ├── Needs_Action/           # Requires decisions
│   ├── Done/                   # Completed
│   ├── Pending_Approval/       # Awaiting approval
│   ├── Approved/               # Ready to execute
│   ├── Rejected/               # Rejected actions
│   ├── Active_Tasks/           # Processing
│   ├── Business_Handovers/     # Weekly reports
│   ├── Dashboard.md            # Status
│   └── Company_Handbook.md     # Guidelines
│
├── agent_skills/               # Core code
│   ├── core/
│   │   ├── config.py           # Configuration
│   │   ├── vault_client.py     # Obsidian I/O
│   │   ├── qwen_client.py      # AI integration
│   │   ├── approval.py         # HITL
│   │   ├── orchestrator.py     # Task management
│   │   └── business_handover.py # Briefings
│   ├── skills/
│   │   ├── email_triage.py
│   │   ├── document_summarization.py
│   │   ├── task_classification.py
│   │   └── email_send.py       # Send emails
│   ├── watchers/
│   │   ├── base_watcher.py
│   │   ├── gmail_watcher.py
│   │   └── file_watcher.py
│   └── main.py                 # Entry point
│
├── tests/                      # Unit tests (81)
├── pyproject.toml              # Dependencies
└── README.md                   # This file
```

---

## 🔍 Troubleshooting

### AI Employee Not Starting

```bash
# Check if already running
ps aux | grep ai-employee

# Kill all instances
pkill -f ai-employee

# Check logs
cat /tmp/ai_employee.log
```

### Gmail Not Connecting

```bash
# Test IMAP connection
uv run python -c "
import imaplib
mail = imaplib.IMAP4_SSL('imap.gmail.com')
mail.login('your-email@gmail.com', 'your-app-password')
print('Gmail OK' if mail.select('inbox')[0] == 'OK' else 'Gmail FAIL')
"
```

### Files Not Processing

```bash
# Check watch folder
ls -la ~/Desktop/MyWorkFolder/

# Check vault folders
ls ObsidianVault/Inbox/
ls ObsidianVault/Needs_Action/

# Check logs
tail -f /tmp/ai_employee.log
```

### Qwen/Ollama Not Available

```bash
# Check Ollama is running
ollama list

# Pull model if needed
ollama pull qwen2.5:7b

# Test connection
curl http://localhost:11434/api/tags
```

---

## 🎯 Quick Reference

### Start
```bash
uv run ai-employee --gmail --email "you@gmail.com" --app-password "your-password" --watch-dir ~/MyWorkFolder
```

### Stop
```bash
pkill -f ai-employee
```

### Test File
```bash
echo "TODO: Test" > ~/MyWorkFolder/test.txt
```

### Check Results
```bash
ls -lt ObsidianVault/Needs_Action/
```

### View Logs
```bash
tail -f /tmp/ai_employee.log
```

### Run Tests
```bash
uv run pytest tests/ -v
```

---

## 📊 Current Status

| Component | Status | Details |
|-----------|--------|---------|
| **File Watcher** | ✅ Active | Event-driven |
| **Gmail Reader** | ✅ Active | 60s interval |
| **Gmail Sender** | ✅ Ready | HITL approval |
| **Skills** | ✅ Active | 4 skills loaded |
| **Processing Loop** | ✅ Active | 10s interval |

---

## 🤝 Contributing

1. Fork the repository
2. Create a feature branch (`git checkout -b feature/amazing-feature`)
3. Commit your changes (`git commit -m 'Add amazing feature'`)
4. Push to the branch (`git push origin feature/amazing-feature`)
5. Open a Pull Request

---

## 📝 License

This project is open source and available under the MIT License.

---

**Your AI Employee is ready to use! 🎉**

- **File watching:** Event-driven
- **Gmail monitoring:** Configurable interval
- **Email sending:** Human-in-the-Loop approval
- **Auto-processing:** Every 10 seconds

Configure your credentials and drop a file in your watch folder to test!
