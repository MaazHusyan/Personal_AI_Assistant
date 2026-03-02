# AI Employee - Complete Guide

> **Autonomous AI Assistant with Gmail + File Monitoring**  
> Reads emails, processes files, manages tasks, and sends emails (with approval)

---

## 🚀 Quick Start

### Your Current Setup

| Setting | Value |
|---------|-------|
| **Watch Folder** | `~/Desktop/MyWorkFolder` |
| **Gmail** | `mazhusyan120@gmail.com` |
| **Vault** | `~/Desktop/Personal_AI_Assistant/ObsidianVault` |
| **Status** | ✅ Running |

### Start AI Employee

```bash
cd ~/Desktop/Personal_AI_Assistant
uv run ai-employee --gmail --email mazhusyan120@gmail.com --app-password "shcbnyvpqcccejcs" --watch-dir ~/Desktop/MyWorkFolder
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
| 📁 **Watch Files** | Detects new files in `~/Desktop/MyWorkFolder` |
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
│  │mazhusyan... │  │~/Desktop/MyWork..│                      │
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

### Sending Emails (HITL)

**All outgoing emails require approval:**

```
1. Create request → /Pending_Approval/SEND_EMAIL_*.md
2. Review in Obsidian
3. Move to /Approved
4. AI sends within 60 seconds
```

**Send an Email:**

```bash
# Create approval request
cat > ~/Desktop/Personal_AI_Assistant/ObsidianVault/Pending_Approval/SEND_TEST.md << 'EOF'
---
type: approval_request
action_type: send_email
---

# Send Email

**To**: recipient@example.com  
**Subject**: Test Email  
**CC**: (optional)

## Body

Dear Recipient,

This is a test email from AI Employee.

Best regards,
Your Name
EOF

# Approve and send
mv ~/Desktop/Personal_AI_Assistant/ObsidianVault/Pending_Approval/SEND_TEST.md \
   ~/Desktop/Personal_AI_Assistant/ObsidianVault/Approved/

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
ls -lt ~/Desktop/Personal_AI_Assistant/ObsidianVault/Needs_Action/

# View processed file
cat ~/Desktop/Personal_AI_Assistant/ObsidianVault/Needs_Action/FILE_*.md | head -30
```

### Test Email Receiving

```bash
# Send yourself an email
# Wait 60 seconds, check vault
ls -lt ~/Desktop/Personal_AI_Assistant/ObsidianVault/Inbox/
```

### Test Email Sending

```bash
# Create and approve email (see example above)
# Check logs after 60 seconds
tail -f /tmp/ai_employee.log | grep "Email sent"
```

### Run Unit Tests

```bash
cd ~/Desktop/Personal_AI_Assistant
uv run pytest tests/ -v
```

**Expected:** 81 tests pass

---

## 📊 Weekly Briefings

Auto-generated every time you call:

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

**Location:** `/Business_Handovers/Weekly_Briefing_*.md`

---

## 🎯 Usage Examples

### 1. Process a Task

```bash
# Drop a task file
cat > ~/Desktop/MyWorkFolder/task.txt << 'EOF'
URGENT: Call client back

Priority: High
Client: ABC Corp
Issue: Server down
Contact: john@abccorp.com

Action needed:
- Check server logs
- Restart service
- Notify client
EOF

# Check result (wait 5 seconds)
cat ~/Desktop/Personal_AI_Assistant/ObsidianVault/Needs_Action/FILE_*.md
```

### 2. Approve Payment

```bash
# AI creates approval request
# Check: ls ObsidianVault/Pending_Approval/

# Review and approve
mv ObsidianVault/Pending_Approval/PAYMENT_*.md ObsidianVault/Approved/

# AI executes automatically
```

### 3. Send Email Programmatically

```python
from agent_skills.skills import EmailSendSkill
from agent_skills.core import VaultClient, Config

config = Config()
vault = VaultClient(config)

# Create skill (requires Gmail)
skill = EmailSendSkill(vault, gmail_watcher)

# Send with approval
result = skill.execute(
    to="client@example.com",
    subject="Project Update",
    body="Dear Client,\n\nHere's the update..."
)

print(f"Approval file: {result.output['file']}")
# Move file to /Approved to send
```

### 4. Generate Weekly Report

```python
from agent_skills.core import BusinessHandover

handover = BusinessHandover(vault_path="ObsidianVault")
briefing = handover.generate_and_save()

print(f"Briefing saved: {briefing.file_path}")
```

---

## 🛠️ Configuration

### Environment Variables

```bash
export QWEN_API_URL="http://localhost:11434"  # Ollama
export QWEN_MODEL="qwen2.5:7b"
```

### Gmail Setup

**Already configured:**
- Email: `mazhusyan120@gmail.com`
- Auth: IMAP with app password
- Scopes: Read + Send

**To re-authenticate:**
```bash
rm token.json  # Delete old token
# Restart AI Employee - will prompt for OAuth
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
mail.login('mazhusyan120@gmail.com', 'shcbnyvpqcccejcs')
print('Gmail OK' if mail.select('inbox')[0] == 'OK' else 'Gmail FAIL')
"
```

### Files Not Processing

```bash
# Check watch folder
ls -la ~/Desktop/MyWorkFolder/

# Check vault folders
ls ~/Desktop/Personal_AI_Assistant/ObsidianVault/Inbox/
ls ~/Desktop/Personal_AI_Assistant/ObsidianVault/Needs_Action/

# Check logs
tail -f /tmp/ai_employee.log
```

### Email Not Sending

```bash
# Check approved emails
ls ~/Desktop/Personal_AI_Assistant/ObsidianVault/Approved/

# Check logs for send errors
tail -f /tmp/ai_employee.log | grep -i "email"
```

---

## 📊 Current Status

| Component | Status | Details |
|-----------|--------|---------|
| **File Watcher** | ✅ Running | `~/Desktop/MyWorkFolder` |
| **Gmail Reader** | ✅ Running | 60s interval |
| **Gmail Sender** | ✅ Ready | HITL approval |
| **Skills** | ✅ Active | 4 skills loaded |
| **Processing Loop** | ✅ Active | 10s interval |

---

## 🎯 Quick Reference

### Start
```bash
uv run ai-employee --gmail --email mazhusyan120@gmail.com --app-password "shcbnyvpqcccejcs" --watch-dir ~/Desktop/MyWorkFolder
```

### Stop
```bash
pkill -f ai-employee
```

### Test File
```bash
echo "TODO: Test" > ~/Desktop/MyWorkFolder/test.txt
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

**Your AI Employee is fully operational! 🎉**

- **File watching:** Active
- **Gmail monitoring:** Active  
- **Email sending:** Ready (with approval)
- **Auto-processing:** Every 10 seconds

Drop a file in `~/Desktop/MyWorkFolder` or send an email to test it now!
