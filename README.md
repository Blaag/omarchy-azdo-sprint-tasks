# Azure DevOps Sprint Tasks for Omarchy

An Omarchy bar widget that lists `Task` work items from a team's current Azure
DevOps sprint. Each row shows the work-item number, title, and state; selecting
it opens the work item in the browser.

Tasks are sorted with active work first, followed by blocked or paused work,
other states, and completed work. An optional identity filter limits results to
one assignee.

![Azure DevOps Sprint Tasks widget](assets/omarchy-azdo-sprint-tasks.png)

## Requirements

- Omarchy with plugin support
- Python 3
- `secret-tool` and an unlocked Secret Service keyring
- An Azure DevOps PAT with only **Work Items: Read** access

## Installation

Install and enable the plugin from GitHub:

```bash
omarchy plugin add "https://github.com/Blaag/omarchy-azdo-sprint-tasks.git" --enable --yes
```

Configure the required Azure DevOps context. Quote values that contain spaces:

```bash
omarchy bar set azdo.sprint-tasks organization "YOUR_ORGANIZATION"
omarchy bar set azdo.sprint-tasks project "YOUR_PROJECT"
omarchy bar set azdo.sprint-tasks team "YOUR_TEAM"
omarchy bar set azdo.sprint-tasks assignedTo "person@example.com"
```

Set `assignedTo` to an empty string to show tasks assigned to anyone:

```bash
omarchy bar set azdo.sprint-tasks assignedTo ""
```

The refresh interval defaults to five minutes and accepts 60 through 3600
seconds:

```bash
omarchy bar set azdo.sprint-tasks refreshIntervalSec 600
```

## PAT Setup

Store the PAT with the plugin helper. The prompt does not echo the value or put
it in shell history:

```bash
"$HOME/.config/omarchy/plugins/azdo.sprint-tasks/azdo_tasks.py" store-token
```

The helper stores the PAT in Secret Service under these attributes:

```text
service = azure-devops
account = $USER
```

The equivalent direct command is:

```bash
secret-tool store --label="Azure DevOps PAT" service azure-devops account "$USER"
```

Open the panel or middle-click the widget to verify the connection. Authentication
errors usually mean the PAT expired or lacks **Work Items: Read** access.

## Controls

- Left click: open or close the task list
- Middle click: refresh
- Up/Down or `j`/`k`: select a task
- Enter: open the selected task
- `R`: refresh
- Escape: close

The panel refreshes whenever it opens and on the configured interval. A failed
refresh leaves the last successful task list visible and displays an actionable
error.

## Privacy And Security

The PAT is retrieved only while making an Azure DevOps request. It is not placed
in command arguments, environment variables, plugin settings, source files, or
logs. The plugin sends the configured organization, project, team, optional
assignee, and work-item queries directly to `https://dev.azure.com`; it has no
telemetry and contacts no other application service.

Widget settings are ordinary nonsecret values in Omarchy's shell configuration.
Avoid publishing that configuration if its organization or identity is private.

## Updating

```bash
omarchy plugin update azdo.sprint-tasks --yes
```

## Removal

Remove the PAT first if no other local tool uses the same Secret Service entry:

```bash
"$HOME/.config/omarchy/plugins/azdo.sprint-tasks/azdo_tasks.py" clear-token
```

Then remove the plugin:

```bash
omarchy plugin remove azdo.sprint-tasks --yes
```

Removing the plugin does not remove the PAT automatically.

## Development

See [CONTRIBUTING.md](CONTRIBUTING.md) for local installation and testing.
