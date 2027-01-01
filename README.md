# Update Monitor
## Outline
- Automated python script to check for updated apt packages, github releases and docker image updates
- Automatic security updates enabled in Ubuntu
- Other updates and any requiring a reboot need manual intervention to avoid updates breaking the system
- Cron job to time, database to track updates and then notify user
- Files will follow FHS (File Hierarchy Standard) as not containerised.
## Implementation
### python script
- See repo
- Creates a database to track updates, and whether it's been actioned
- For each source
    - checks for updates
    - if updates available the database is updated
    - updates are collated and sent to pushover for notification
- Code layout: `update_monitor.py` is the entry point; the logic lives in the `umon/` package (see below)
- Move the script and the `umon/` folder to local executables and make executable
- **Note for docker:** if the tag is pinned to a specific version, the docker check will not flag any changes, as this is a digest check, so for specific releases the digest *shouldn't* change. If the latest tag is used then the digest will change when a new version is released and this will flag and be notified. For pinned images the github repo should be checked.
```bash
sudo cp -r update_monitor.py umon /usr/local/bin/ && sudo chmod +x /usr/local/bin/update_monitor.py
```

### Architecture (SOLID layout)
- `umon/monitors/` - **what** is watched. Each monitor implements `Monitor` (`name`, `from_config`, `is_available`, `check`) and returns `Finding`s. Included: `apt`, `dnf` (Fedora/RHEL, not yet run on a real host), `system` (reboot pending), `github`, `docker`.
- `umon/notifiers/` - **how** the user is told. Each notifier implements `Notifier` (`from_config`, `send`). Included: `pushover`.
- `umon/storage/` - **where** findings are kept. `UpdateStore` is the database interface; `sqlite` is the default backend. Every monitor's findings go into the same store, keyed by monitor name. Select the backend with `database = sqlite` in `[general]`; the SQLite file is set by `db_path`.
- `umon/service.py` - runs the selected monitors, stores results, sends notifications. It depends only on the interfaces.
- `umon/app.py` - the only place that maps config to concrete implementations. Registries live in `umon/monitors/__init__.py` and `umon/notifiers/__init__.py`.

To add a monitor, notifier or database: write a subclass, add it to its registry, and select it in the config. Nothing else changes. A new database backend should pass the shared contract tests in `tests/test_storage.py`.

### conf file
- See repo
- General data about system info
- Pushover user_key
- Each source of update then has it's own app token, so different updates will show a different icon, also each source has it's own config
- renotify section to set number of days before notification is resent
- `[general] monitors = apt, system, docker` chooses which monitors run (default: all registered). A monitor listed here still does not run if its section sets `enabled = false`.
- `[general] notifier = pushover` chooses the notification provider (default: pushover)
- Each monitor's section may set its own `app_token` for pushover (e.g. `[apt] app_token`)
- Move conf file to system wide configs and only allow admin to read
```bash
sudo mv update-monitor.conf /etc/ && sudo chmod 600 /etc/update-monitor.conf
```
### Create folder for sql database
- Create folder for peristent db
```bash
sudo mkdir -p /var/lib/update-monitor
```
- Check
```bash
sudo update_monitor.py test-notify   # confirm Pushover works
sudo update_monitor.py check         # first run
```
### Cronjob
- Needs to be added to admin cronjob
```bash
sudo crontab -e
# 0 8 * * * /usr/local/bin/update_monitor.py check >> /var/log/update-monitor.log 2>&1
```
- Will run at 8am every morning and log the output.
## After check

### General
- will need to run ```./update_monitor.py done <guid>``` or ```./update_monitor.py done-all``` once updates are completed to update the database
### Ubuntu
-
```bash
sudo apt update
sudo apt upgrade
sudo apt remove # optional, run periodically
```
### Docker image update
- If latest image go straight to
```bash
docker compose pull && docker compose up -d
docker image prune
```
- If pinned the update will be from Github. First update .env file with new version and then follow docker instructions
### Github
- Will notify of a new release, then needs manual assessment of whether the new release should be actioned.
- If a git repo for a docker image, then follow commands for docker image update.

## Notes
- Specifacally for apt updates. Script runs ```apt update``` to get latest packages. It also performs a check of packages that have been actioned by unnatended upgrades

- Python Scripts coming from windows needs dos2unix installed to to stop issues with CR+LF vs LF
```bash
sudo apt install dos2unix
```
- Then
```bash
dos2unix /path/to/file
```
- Or Change VSCode to LF not CR+LF

### Locations
- apt
    - Ubuntu
- docker images
    - mcgalaxy
    - samba? - change to better image
- Github
    - docker images
        - wireguard
        - pi-hole
        - unbound

## Troubleshooting

- Test notifications working
```bash
sudo update_monitor.py test-notify
```

- Check cron
```bash
sudo crontab -l                        # is the entry still there?
grep CRON /var/log/syslog | tail       # did cron *attempt* it recently?
```

- Check log
```bash
tail -20 /var/log/update-monitor.log
```

- Find unatended upgrades
```bash
grep -A3 "Packages that will be upgraded" /var/log/unattended-upgrades/unattended-upgrades.log | tail
ls /var/run/reboot-required 2>/dev/null && echo "reboot pending"
```