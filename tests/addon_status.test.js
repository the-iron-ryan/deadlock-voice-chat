// The start-up line's script against fake Panorama panels:  node --test "tests/*.test.js"
//
// This checks the script's logic (when the line is shown, what it says, how
// it goes away). The fakes behave as the game was seen to for the settings
// slider: a picture panel is as wide as its picture times the interface scale
// once it has loaded, and 0 before. Whether the line looks right in the game
// only playing it can say.
const test = require("node:test");
const assert = require("node:assert");
const fs = require("node:fs");
const path = require("node:path");
const vm = require("node:vm");

const source = fs.readFileSync(path.join(__dirname, "../addon/panorama/scripts/dlv_status.vts"), "utf8");
const SCALE = 2;

class Panel {
    constructor(paneltype, id = "", parent = null) {
        Object.assign(this, { paneltype, id, kids: [], parent, style: {}, alive: true,
            actualuiscale_x: SCALE, actuallayoutwidth: 0 });
        if (parent) parent.kids.push(this);
    }
    IsValid() { return this.alive; }
    DeleteAsync() { this.alive = false; this.parent.kids = this.parent.kids.filter((k) => k !== this); }
    MoveChildBefore(child, before) {
        this.kids = this.kids.filter((k) => k !== child);
        this.kids.splice(this.kids.indexOf(before), 0, child);
    }
    FindChildTraverse(id) {
        for (const kid of this.kids) {
            if (kid.id === id) return kid;
            const deeper = kid.FindChildTraverse(id);
            if (deeper) return deeper;
        }
        return null;
    }
}

// The chat panel with the script running in it, and a voice server that is
// `server.level` along (0 to 99, 100 for ready, null: nothing answers).
function chat({ level = null } = {}) {
    const host = new Panel("CitadelChat");
    new Panel("Panel", "ChatLinesArea", host);
    const controls = new Panel("Panel", "ChatControls", host);
    const server = { level, requests: [] };
    const scheduled = [];
    const $ = {
        GetContextPanel: () => host,
        CreatePanel(type, parent, id) {
            const p = new Panel(type, id, parent);
            p.SetImage = (address) => {
                const url = new URL(address);
                if (server.level === null) return;                   // nothing answers
                server.requests.push(url);
                p.actuallayoutwidth = (16 + 3 * server.level) * SCALE;
            };
            return p;
        },
        Schedule: (delay, fn) => { scheduled.push(fn); },
        Msg: () => {},
    };
    const clock = { now: 1000000 };
    vm.runInNewContext(source, { $, DlvBoot: { port: 8765, token: "secret" }, URL, Date: { now: () => clock.now } });
    const tick = (seconds = 0.1) => { clock.now += seconds * 1000; scheduled.splice(0).forEach((fn) => fn()); };
    const run = (seconds) => { for (let i = 0; i < Math.round(seconds * 10); i++) tick(); };
    const line = () => host.FindChildTraverse("DlvStatus");
    const asking = () => scheduled.length > 0;
    return { host, controls, server, tick, run, line, asking };
}

test("it asks the voice server on this machine, with the add-on's token", () => {
    const c = chat({ level: 10 });
    c.run(1);
    const url = c.server.requests[0];
    assert.equal(url.origin + url.pathname, "http://127.0.0.1:8765/game/status.png");
    assert.equal(url.searchParams.get("t"), "secret");
});

test("while the voices start, the line says how far they are", () => {
    const c = chat({ level: 12 });
    c.run(1.5);
    assert.equal(c.line().text, "Voice chat starting 12%");
    assert.equal(c.line().paneltype, "Label");
    c.server.level = 57;
    c.run(1.5);
    assert.equal(c.line().text, "Voice chat starting 57%");
    assert.notEqual(c.line().style.color, "#5fe36a");
});

test("the line sits under the chat lines, above the box you type in", () => {
    const c = chat({ level: 12 });
    c.run(1.5);
    const order = c.host.kids.map((k) => k.id);
    assert.equal(order.indexOf("DlvStatus"), order.indexOf("ChatControls") - 1);
    assert.equal(c.line().hittest, false);
});

test("a voice server that starts again is followed from where it is", () => {
    const c = chat({ level: 60 });
    c.run(1.5);
    c.server.level = 8;
    c.run(1.5);
    assert.equal(c.line().text, "Voice chat starting 8%");
});

test("once they can speak it says ready in green, blinks, fades and is gone", () => {
    const c = chat({ level: 80 });
    c.run(1.5);
    c.server.level = 100;
    c.run(1.3);
    const line = c.line();
    assert.equal(line.text, "Voice chat ready");
    assert.equal(line.style.color, "#5fe36a");
    const seen = new Set();
    for (let i = 0; i < 14; i++) { seen.add(line.style.opacity); c.tick(); }
    assert.deepEqual([...seen].sort(), ["0.3", "1.0"]);              // it blinked
    c.run(1.5);                                                      // stood, and began to fade
    const fading = Number(line.style.opacity);
    assert.ok(fading > 0 && fading < 1, `fading at ${line.style.opacity}`);
    c.run(2);
    assert.equal(c.line(), null);
    assert.equal(c.host.kids.length, 2);                             // nothing of the script's is left in the panel
    assert.equal(c.asking(), false);                                 // and it has stopped
});

test("it does not ask again once the voices are ready", () => {
    const c = chat({ level: 80 });
    c.run(1.5);
    c.server.level = 100;
    c.run(1.3);
    const asked = c.server.requests.length;
    c.run(10);
    assert.equal(c.server.requests.length, asked);
});

test("voices that are up already when the panel loads are not written about", () => {
    const c = chat({ level: 100 });
    c.run(3);
    assert.equal(c.line(), null);
    assert.equal(c.host.kids.length, 2);
    assert.equal(c.asking(), false);
    assert.equal(c.server.requests.length, 1);
});

test("with no voice server nothing is shown, and it keeps asking", () => {
    const c = chat({ level: null });
    c.run(30);
    assert.equal(c.line(), null);
    const replies = () => c.host.kids.filter((k) => k.id.startsWith("DlvStatusReply"));
    assert.equal(replies().length, 1);                               // one request's panel at a time
    const asked = Number(replies()[0].id.replace("DlvStatusReply", ""));
    assert.ok(asked >= 25 && asked <= 31, `asked ${asked} times in 30 s`);
    c.server.level = 30;                                             // the voices come up after all
    c.run(2);
    assert.equal(c.line().text, "Voice chat starting 30%");
});

test("voices that stop before they are ready take the line away, and it comes back with them", () => {
    const c = chat({ level: 50 });
    c.run(1.5);
    c.server.level = null;
    c.run(8);
    assert.equal(c.line(), null);
    c.server.level = 5;                                              // started again, from the beginning
    c.run(2.5);
    assert.equal(c.line().text, "Voice chat starting 5%");
});

test("an answer of a size that says nothing is ignored", () => {
    const c = chat({ level: 20 });
    c.run(1.5);
    c.server.level = 20.5;                                           // between two steps
    c.run(1.5);
    assert.equal(c.line().text, "Voice chat starting 20%");
});
