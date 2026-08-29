const assert = require("node:assert/strict");
const model = require("../Model.js");

const parsed = model.parsePayload(JSON.stringify({
  sprint: { id: "s1", name: "Sprint 1", path: "Infra\\Sprint 1" },
  tasks: [{ id: 42, title: "Rotate credentials", state: "In Progress", url: "https://dev.azure.com/example/42" }]
}));
assert.equal(parsed.ok, true);
assert.equal(parsed.sprint.name, "Sprint 1");
assert.deepEqual(parsed.tasks[0], {
  id: 42,
  title: "Rotate credentials",
  state: "In Progress",
  url: "https://dev.azure.com/example/42"
});

assert.equal(model.parsePayload("not json").ok, false);
assert.equal(model.parsePayload("{}").ok, false);
assert.equal(model.statusTone("Done"), "done");
assert.equal(model.statusTone("In Progress"), "active");
assert.equal(model.statusTone("On Hold"), "hold");
assert.equal(model.statusTone("New"), "neutral");
assert.deepEqual(
  model.sortTasks([
    { id: 1, state: "Done" },
    { id: 2, state: "Not Started" },
    { id: 3, state: "On Hold" },
    { id: 4, state: "In Progress" },
    { id: 5, state: "Active" },
    { id: 6, state: "Closed" }
  ]).map(task => task.id),
  [4, 5, 3, 2, 1, 6]
);
assert.deepEqual(
  model.parsePayload(JSON.stringify({
    sprint: { name: "Sprint" },
    tasks: [
      { id: 1, state: "Done", url: "https://dev.azure.com/example/1" },
      { id: 2, state: "In Progress", url: "https://dev.azure.com/example/2" }
    ]
  })).tasks.map(task => task.id),
  [2, 1]
);
assert.equal(model.countLabel(3, false), "󰄲 3");
assert.equal(model.countLabel(3, true), "󰄲");
assert.equal(model.plainLabel("<img src='https://example.com'>"), "[img src='https://example.com']");
assert.equal(model.parsePayload(JSON.stringify({
  sprint: { name: "Sprint" },
  tasks: [{ id: 1, url: "https://example.com/1" }, { id: "bad", url: "https://dev.azure.com/example/2" }]
})).tasks.length, 0);

console.log("Model.js tests passed");
