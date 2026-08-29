function parsePayload(raw) {
  var parsed
  try {
    parsed = JSON.parse(String(raw || "").trim())
  } catch (error) {
    return { ok: false, error: "Azure DevOps returned invalid task data" }
  }

  if (!parsed || typeof parsed !== "object" || !parsed.sprint || !Array.isArray(parsed.tasks))
    return { ok: false, error: "Azure DevOps returned incomplete task data" }

  var tasks = []
  for (var i = 0; i < parsed.tasks.length && i < 1000; i++) {
    var source = parsed.tasks[i]
    if (!source || source.id === undefined || !source.url) continue
    var id = Number(source.id)
    var url = String(source.url)
    if (!isFinite(id) || Math.floor(id) !== id || id <= 0) continue
    if (!/^https:\/\/dev\.azure\.com(?:\/|$)/i.test(url)) continue
    tasks.push({
      id: id,
      title: String(source.title || "Untitled task"),
      state: String(source.state || "Unknown"),
      url: url
    })
  }

  return {
    ok: true,
    sprint: {
      id: String(parsed.sprint.id || ""),
      name: String(parsed.sprint.name || parsed.sprint.path || "Current sprint"),
      path: String(parsed.sprint.path || "")
    },
    tasks: sortTasks(tasks)
  }
}

function statusTone(state) {
  var value = String(state || "").trim().toLowerCase()
  if (/^(done|closed|completed|resolved)$/.test(value)) return "done"
  if (/^(blocked|on hold|paused)$/.test(value)) return "hold"
  if (/^(active|in progress|committed|doing)$/.test(value)) return "active"
  return "neutral"
}

function statusRank(state) {
  var tone = statusTone(state)
  if (tone === "active") return 0
  if (tone === "hold") return 1
  if (tone === "done") return 3
  return 2
}

function sortTasks(tasks) {
  return tasks.slice().sort(function(left, right) {
    return statusRank(left.state) - statusRank(right.state)
  })
}

function countLabel(count, vertical) {
  var value = Math.max(0, Number(count) || 0)
  return vertical ? "󰄲" : "󰄲 " + value
}

function plainLabel(value) {
  return String(value || "").replace(/</g, "[").replace(/>/g, "]")
}

if (typeof module !== "undefined") {
  module.exports = {
    parsePayload: parsePayload,
    statusTone: statusTone,
    statusRank: statusRank,
    sortTasks: sortTasks,
    countLabel: countLabel,
    plainLabel: plainLabel
  }
}
