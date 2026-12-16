// The add-on's script against fake Panorama panels:  node --test "tests/*.test.js"
//
// This checks the script's logic (what counts as a new message, what is sent
// for it). It cannot check that the game's panels really look like the fakes;
// only playing the game does that.
const test = require("node:test");
const assert = require("node:assert");
const fs = require("node:fs");
const path = require("node:path");
const vm = require("node:vm");

const source = fs.readFileSync(path.join(__dirname, "../addon/panorama/scripts/dlv_chat.vts"), "utf8");

class Panel {
    constructor(paneltype, id = "", classes = [], parent = null) {
        Object.assign(this, { paneltype, id, classes: new Set(classes), kids: [], parent, attributes: {}, style: {}, alive: true });
        if (parent) parent.kids.push(this);
    }
    IsValid() { return this.alive; }
    Children() { return this.kids; }
    GetParent() { return this.parent; }
    BHasClass(name) { return this.classes.has(name); }
    GetAttributeString(key, fallback) { return key in this.attributes ? this.attributes[key] : fallback; }
    SetAttributeString(key, value) { this.attributes[key] = value; }
    FindChildTraverse(id) {
        for (const kid of this.kids) {
            if (kid.id === id) return kid;
            const deeper = kid.FindChildTraverse(id);
            if (deeper) return deeper;
        }
        return null;
    }
}

function label(parent, text, classes = []) {
    const p = new Panel("Label", "", classes, parent);
    p.text = text;
    return p;
}

// A HUD with a top bar of players and a chat panel, and the script running in the chat panel.
function game(players = [["Ryan", "VYPER"], ["Sam", "HAZE"]]) {
    const hud = new Panel("CitadelHud");
    const topBar = new Panel("Panel", "TopBar", [], hud);
    for (const [name, hero] of players) {
        const player = new Panel("CitadelHudTopBarPlayer", "", [], topBar);
        const names = new Panel("Panel", "PlayerNameNWContainer", [], player);
        label(names, name, ["PlayerName"]);
        label(names, hero, ["HeroName"]);
    }
    const chat = new Panel("CitadelChat", "", [], hud);
    const messages = new Panel("Panel", "ChatMessages", [], chat);
    const requests = [], scheduled = [];
    const $ = {
        GetContextPanel: () => chat,
        CreatePanel(type, parent, id) {
            const p = new Panel(type, id, [], parent);
            p.SetImage = (url) => requests.push(new URL(url));
            return p;
        },
        Schedule: (delay, fn) => { scheduled.push(fn); },
        Msg: () => {},
    };
    // The script's clock stands still unless a test moves it on.
    const clock = { now: 1000000 };
    vm.runInNewContext(source, { $, DlvBoot: { port: 8765, token: "secret", debug: false }, URL, Date: { now: () => clock.now } });
    const tick = (seconds = 0) => { clock.now += seconds * 1000; const run = scheduled.splice(0); run.forEach((fn) => fn()); };
    // `bare` is how the game draws a player's second message in a row: no sender, no channel.
    function row({ sender = "Ryan", channel = "ALL", text = "", kind = "Text", classes = [], system = false, bare = false } = {}) {
        const r = new Panel("Panel", "", ["ChatMessage", "Expired", ...classes], messages);
        const image = new Panel("Panel", "SenderImage", system ? ["SenderLocalClient"] : bare ? [] : ["SenderHeroImage"], r);
        void image;
        const body = new Panel("Panel", "", ["MessageBody"], r);
        const source = new Panel("Panel", "MessageSource", [], body);
        if (!bare) {
            label(source, "[" + channel + "]", ["ChannelName"]);
            label(source, sender, ["SenderName"]);
        }
        const contents = new Panel("Panel", "MessageContents", [kind], body);
        const said = label(contents, text);
        return { panel: r, said, contents };
    }
    const sentFields = () => requests.map((u) => Object.fromEntries(u.searchParams));
    return { tick, row, requests, sentFields, chat, messages, topBar };
}

test("what is already in the chat when the panel loads is not sent", () => {
    const g = game();
    g.row({ text: "said before we were listening" });
    g.tick();
    g.tick();
    assert.equal(g.requests.length, 0);
});

test("a new typed message is sent once, with its sender, hero, channel and side", () => {
    const g = game();
    g.tick();
    g.row({ sender: "Sam", channel: "ALLIES", text: "push mid, now!", classes: ["IsEnemy"] });
    g.tick();
    g.tick();
    assert.equal(g.requests.length, 1);
    const url = g.requests[0];
    assert.equal(url.origin + url.pathname, "http://127.0.0.1:8765/game/chat.png");
    const sent = g.sentFields()[0];
    assert.deepEqual(
        { k: sent.k, p: sent.p, h: sent.h, c: sent.c, m: sent.m, o: sent.o, t: sent.t, n: sent.n },
        { k: "text", p: "Sam", h: "HAZE", c: "ALLIES", m: "push mid, now!", o: "enemy", t: "secret", n: "1" });
});

test("ping-menu rows and the game's own lines are marked as such", () => {
    const g = game();
    g.tick();
    g.row({ text: "Headed to York", kind: "Ping" });
    g.row({ sender: "System", text: "Chat currently disabled", system: true });
    g.tick();
    assert.deepEqual(g.sentFields().map((f) => f.k), ["ping", "system"]);
});

test("a row is sent when it is filled in, and again when the game reuses it for new words", () => {
    const g = game();
    g.tick();
    const r = g.row({ text: "" });
    g.tick();
    assert.equal(g.requests.length, 0);
    r.said.text = "one";
    g.tick();
    g.tick();
    r.said.text = "two";
    g.tick();
    assert.deepEqual(g.sentFields().map((f) => f.m), ["one", "two"]);
});

test("a second message in a row from one player, drawn without a name, is still that player's", () => {
    // Seen in the game on 2026-12-11: the follow-up row has an empty MessageSource.
    const g = game();
    g.tick();
    g.row({ sender: "Sam", channel: "ALLIES", text: "first" });
    g.tick();
    g.row({ text: "second", bare: true });
    g.row({ text: "third", bare: true });
    g.tick();
    g.row({ sender: "Ryan", channel: "ALL", text: "mine" });
    g.row({ text: "mine too", bare: true });
    g.tick();
    assert.deepEqual(g.sentFields().map((f) => [f.p, f.h, f.c, f.m]), [
        ["Sam", "HAZE", "ALLIES", "first"], ["Sam", "HAZE", "ALLIES", "second"], ["Sam", "HAZE", "ALLIES", "third"],
        ["Ryan", "VYPER", "ALL", "mine"], ["Ryan", "VYPER", "ALL", "mine too"]]);
});

test("your own messages are marked as yours", () => {
    const g = game();
    g.tick();
    g.row({ text: "mine", classes: ["IsSelf"] });
    g.tick();
    assert.equal(g.sentFields()[0].o, "self");
});

test("no hero is claimed for an unknown name, or for a name two players share", () => {
    const g = game([["Twin", "LASH"], ["Twin", "WRAITH"], ["Ryan", "VYPER"]]);
    g.tick();
    g.row({ sender: "Twin", text: "who am I" });
    g.row({ sender: "Stranger", text: "hello" });
    g.row({ sender: "Ryan", text: "hi" });
    g.tick();
    assert.deepEqual(g.sentFields().map((f) => f.h), ["", "", "VYPER"]);
});

test("text survives the trip: markup is dropped, symbols are escaped", () => {
    const g = game();
    g.tick();
    g.row({ text: "50% & rising <b>fast</b> #1 ¿qué? ok" });
    g.tick();
    assert.equal(g.sentFields()[0].m, "50% & rising fast #1 ¿qué? ok");
});

test("several messages in one moment are all sent, in order, four to a tick", () => {
    const g = game();
    g.tick();
    for (let i = 1; i <= 6; i++) g.row({ text: "line " + i });
    g.tick();
    assert.equal(g.requests.length, 4);
    g.tick();
    assert.deepEqual(g.sentFields().map((f) => f.m), ["line 1", "line 2", "line 3", "line 4", "line 5", "line 6"]);
    assert.deepEqual(g.sentFields().map((f) => f.n), ["1", "2", "3", "4", "5", "6"]);
    assert.equal(new Set(g.sentFields().map((f) => f.s)).size, 1);
});

test("the script stops when its panel is gone", () => {
    const g = game();
    g.tick();
    g.chat.alive = false;
    g.tick();
    g.row({ text: "nobody home" });
    g.tick();
    assert.equal(g.requests.length, 0);
});

test("the heroes in the match are said once the top bar has settled, and again when it changes", () => {
    const g = game([["Ryan", "VYPER"], ["Sam", "HAZE"], ["Twin", "LASH"], ["Twin", "HAZE"], ["Late", "{s:hero_name}"]]);
    g.tick();
    g.tick(1);                                         // it may still be filling in
    assert.equal(g.requests.length, 0);
    g.tick(1);
    g.tick(1);
    assert.deepEqual(g.sentFields().map((f) => [f.k, f.m]), [["roster", "HAZE|LASH|VYPER"]]);
    g.tick(5);
    assert.equal(g.requests.length, 1);                // said once
    const late = g.topBar.kids[4].kids[0].kids[1];
    late.text = "WRAITH";                              // the last player's hero appears
    for (let i = 0; i < 4; i++) g.tick(1);
    assert.deepEqual(g.sentFields().map((f) => f.m), ["HAZE|LASH|VYPER", "HAZE|LASH|VYPER|WRAITH"]);
});
