// The settings slider's script against fake Panorama panels:  node --test "tests/*.test.js"
//
// This checks the script's logic (when the slider is moved to where the
// loudness stands, what is sent when you move it). The fakes behave as the
// game was seen to on 2026-12-13: a picture panel is as wide as its picture
// times the interface scale once it has loaded, and 0 before.
const test = require("node:test");
const assert = require("node:assert");
const fs = require("node:fs");
const path = require("node:path");
const vm = require("node:vm");

const source = fs.readFileSync(path.join(__dirname, "../addon/panorama/scripts/dlv_settings.vts"), "utf8");
const SCALE = 2;

class Panel {
    constructor(paneltype, id = "", parent = null) {
        Object.assign(this, { paneltype, id, kids: [], parent, classes: new Set(), style: {}, alive: true,
            hovered: false, focused: false, actualuiscale_x: SCALE, actuallayoutwidth: 0 });
        if (parent) parent.kids.push(this);
    }
    IsValid() { return this.alive; }
    BHasClass(name) { return this.classes.has(name); }
    BHasHoverStyle() { return this.hovered; }
    BHasKeyFocus() { return this.focused; }
    BHasDescendantKeyFocus() { return this.focused || this.kids.some((k) => k.BHasDescendantKeyFocus()); }
    DeleteAsync() { this.alive = false; }
    FindChildTraverse(id) {
        for (const kid of this.kids) {
            if (kid.id === id) return kid;
            const deeper = kid.FindChildTraverse(id);
            if (deeper) return deeper;
        }
        return null;
    }
}

// The settings menu with the slider in it, the script running in the menu,
// and a voice server whose loudness is `server.volume` (null: not running).
function menu({ baked = 100, volume = 100 } = {}) {
    const host = new Panel("PopupSettings");
    const row = new Panel("CitadelSettingsSlider", "DlvChatVolume", host);
    const slider = new Panel("Slider", "Slider", row);
    const entry = new Panel("TextEntry", "Value", row);
    entry.text = "";
    const server = { volume, requests: [], lose: 0 };
    const scheduled = [];
    const $ = {
        GetContextPanel: () => host,
        CreatePanel(type, parent, id) {
            const p = new Panel(type, id, parent);
            p.SetImage = (address) => {
                const url = new URL(address);
                if (server.volume === null) return;                  // nothing answers
                if (server.lose > 0) { server.lose--; return; }      // this one goes astray
                server.requests.push(url);
                if (url.searchParams.has("v")) server.volume = Number(url.searchParams.get("v"));
                p.actuallayoutwidth = (16 + 4 * server.volume) * SCALE;
            };
            return p;
        },
        Schedule: (delay, fn) => { scheduled.push(fn); },
        Msg: () => {},
    };
    const clock = { now: 1000000 };
    vm.runInNewContext(source, { $, DlvBoot: { port: 8765, token: "secret", debug: false, volume: baked },
        URL, Date: { now: () => clock.now } });
    const tick = (seconds = 0.1) => { clock.now += seconds * 1000; scheduled.splice(0).forEach((fn) => fn()); };
    const ticks = (n, seconds = 0.1) => { for (let i = 0; i < n; i++) tick(seconds); };
    const drag = (level) => { row.hovered = true; slider.value = level / 100; };
    const shows = () => Math.round(slider.value * 100);
    const sets = () => server.requests.filter((u) => u.searchParams.has("v")).map((u) => Number(u.searchParams.get("v")));
    return { host, row, slider, entry, server, tick, ticks, drag, shows, sets };
}

test("when the menu opens the slider goes to where the loudness stands", () => {
    const m = menu({ baked: 100, volume: 40 });
    m.tick();
    assert.equal(m.shows(), 100);                    // what the add-on was built with, for the first moment
    m.tick();
    assert.equal(m.shows(), 40);                     // what the server says
    assert.equal(m.entry.text, "40%");
    const url = m.server.requests[0];
    assert.equal(url.origin + url.pathname, "http://127.0.0.1:8765/game/volume.png");
    assert.equal(url.searchParams.get("t"), "secret");
    assert.deepEqual(m.sets(), []);                  // it asked; it set nothing
});

test("moving the slider tells the server once, and it is not said again when it has arrived", () => {
    const m = menu({ volume: 100 });
    m.ticks(2);
    m.drag(60);
    m.ticks(30);
    assert.deepEqual(m.sets(), [60]);
    assert.equal(m.server.volume, 60);
    assert.equal(m.entry.text, "60%");
});

test("each place the slider rests on while it is dragged is sent", () => {
    const m = menu({ volume: 100 });
    m.ticks(2);
    for (const level of [90, 80, 70]) { m.drag(level); m.tick(); }
    m.ticks(5);
    assert.deepEqual(m.sets(), [90, 80, 70]);
    assert.equal(m.server.volume, 70);
});

test("a change the server did not get is sent again until it has it", () => {
    const m = menu({ volume: 100 });
    m.ticks(2);
    m.server.lose = 2;
    m.drag(30);
    m.ticks(40);
    assert.equal(m.server.volume, 30);
    assert.deepEqual(m.sets(), [30]);                // the two that went astray never arrived; the third did
});

test("the slider moving with no hand on it is put back and nothing is sent", () => {
    const m = menu({ volume: 70 });
    m.ticks(2);
    m.slider.value = 0;                              // the menu redrawing itself, say
    m.tick();
    assert.equal(m.shows(), 70);
    assert.deepEqual(m.sets(), []);
});

test("with the voices not running the slider stays where it was and a change waits for them", () => {
    const m = menu({ baked: 80, volume: null });
    m.ticks(5);
    assert.equal(m.shows(), 80);
    m.drag(50);
    m.ticks(15);
    assert.equal(m.shows(), 50);                     // it is yours to move all the same
    m.server.volume = 100;                           // the voices come up
    m.ticks(15);
    assert.equal(m.server.volume, 50);
});

test("while the menu is in front of you the slider follows a change made elsewhere", () => {
    const m = menu({ volume: 100 });
    m.ticks(2);
    m.server.volume = 25;                            // dlv-install --volume 25, say
    m.ticks(50);
    assert.equal(m.shows(), 100);                    // menu closed: nobody is looking, nothing is asked
    assert.equal(m.server.requests.length, 1);
    m.host.hovered = true;
    m.ticks(40);
    assert.equal(m.shows(), 25);
});

test("a number typed beside the slider counts as moving it", () => {
    const m = menu({ volume: 100 });
    m.ticks(2);
    m.row.hovered = true;
    m.entry.focused = true;
    m.entry.text = "45";
    m.tick();
    assert.deepEqual(m.sets(), []);                  // still typing
    m.entry.focused = false;
    m.ticks(3);
    assert.equal(m.shows(), 45);
    assert.deepEqual(m.sets(), [45]);
    assert.equal(m.entry.text, "45%");
});
