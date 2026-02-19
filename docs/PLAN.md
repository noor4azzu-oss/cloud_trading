# Project: 24/7 Cloud Trading VPS

## Objective
Establish a reliable, emotion-free trading infrastructure on a Cloud VPS to run MT5 EAs 24/7, controlled exclusively via Telegram.

## Architecture
- **Host:** Ubuntu 22.04 LTS (DigitalOcean/Vultr)
- **Software:** MetaTrader 5 (Linux/Wine) + Custom MQL5 EA
- **Interface:** Telegram Bot API (Inline Buttons for Control)
- **Constraint:** No MT5/Trading apps on phone; only Telegram.

## Phase 1: Infrastructure Setup (Week 1)
- [x] Choose & Provision VPS (User confirmed existing VPS).
- [ ] OS Hardening & Ubuntu Setup (Script generation in progress).
- [ ] Install MT5 via Wine/Docker (Script generation in progress).
- [ ] Setup Telegram Bot API & Connectivity Test.

## Phase 2: System Development (Week 2)
- [ ] Develop MQL5 EA with strict empirical rules.
- [ ] Build Telegram Control Bot (Python/Node).
- [ ] Integrate EA <-> Bot communication.
- [ ] Demo Account Testing.

## Phase 3: Live Deployment (Week 3)
- [ ] Live Account Funding.
- [ ] Performance Monitoring.
- [ ] Rule Adjustment & Optimization.
