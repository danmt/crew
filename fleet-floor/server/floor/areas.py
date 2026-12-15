"""The area registry (#1085, L0): where each day-one area module declares its
/api/v1 routes, its bus types and its hooks, so server.py never changes again.

server.py calls this module and nothing else of the areas' (I11):
    load()             once, in serve(), on every process: imports each module
                       in AREAS and calls its register(reg)
    route(h, m, p, q)  v1_route: a live declared route, or feed.route
    accept_hooks()     joined to the fleet's one bus.Bus on_accept list (I13)
    service_hooks()    joined to services.bus's list
    box_down_hooks()   joined to fleet.on_box_down
    recoveries()       run once after the bus's own recover calls
    starts()           run once per fleet process after its Bus starts; each
                       gets the Fleet and may start a daemon thread

An area module declares, in register(reg):
    reg.route(method, pattern, handler, scope, mutating, guard=None, live=False)
        PATTERN is under /api/v1/, with `{fid}` and `{id}` segments; a
        fleet-scoped one starts `fleets/{fid}/`. A mutating route (POST, PUT,
        PATCH, DELETE) declares guard="csrf": world.csrf_refusal's JSON-only,
        X-Crew-Floor, no-cross-site rule, and the body capped at BODY_MAX.
    reg.bus_type(name, check=None, live=False)
        NAME is a contract type (contract/messages.py); its senders, stream
        and required fields come from there. Only a live one is registered
        with the bus.
    reg.emits(family)   the event families (contract/kinds.py) it records
    reg.on_accept(fn), reg.on_service_accept(fn), reg.on_box_down(fn),
    reg.recover(fn), reg.on_start(fn)

L0 declares every day-one route and type with live=False: no route answers
(the router falls through to feed.route, which answers exactly as it did
before L0), no type reaches the bus (I14), and every hook list is empty. A
lane makes its own declarations live in its own module.

A live route's handler gets a Ctx. For a fleet-scoped route the front
resolves {fid} to the fleet's fleet_uid through the engine database
(floor/enginedb.py, lane L2c's C1), and only after the route is matched as
live: a declared route that is not live never reaches the engine.
"""

import importlib
import json
import re
from dataclasses import dataclass, field

# The day-one areas, in load order. A new area appends one line (a contract PR).
AREAS = ("board", "leases", "dispatch", "jobrec", "findings", "strategies", "trail", "goals", "proposals",
         "rulings", "memory")

PREFIX = "/api/v1/"
METHODS = ("GET", "POST", "PUT", "PATCH", "DELETE")
MUTATING = ("POST", "PUT", "PATCH", "DELETE")
SCOPES = ("host", "fleet")
GUARDS = ("csrf",)
# A v1 request body's most bytes, as /api/command's.
BODY_MAX = 64 * 1024
# A list route's most rows a page.
PAGE_MAX = 200
SEGMENT_RE = re.compile(r"\A[A-Za-z0-9][A-Za-z0-9._-]{0,127}\Z")


@dataclass(frozen=True)
class Route:
    area: str
    method: str
    pattern: str
    handler: object
    scope: str
    mutating: bool
    guard: str = None
    live: bool = False

    @property
    def key(self):
        """The route's name in its area's fixture file and in version()."""
        return "%s %s%s" % (self.method, PREFIX, self.pattern)


@dataclass
class Ctx:
    """What a live route's handler gets."""
    fid: str
    fleet_uid: str
    actor: str
    method: str
    path: str
    params: dict
    query: str
    body: object


@dataclass
class Registry:
    routes: list = field(default_factory=list)
    bus_types: dict = field(default_factory=dict)
    families: dict = field(default_factory=dict)
    hooks: dict = field(default_factory=lambda: {"accept": [], "service_accept": [], "box_down": [],
                                                 "recover": [], "start": []})
    area: str = ""

    def route(self, method, pattern, handler, scope, mutating, guard=None, live=False):
        if method not in METHODS:
            raise ValueError("%s %s: method" % (method, pattern))
        if scope not in SCOPES:
            raise ValueError("%s %s: scope %r" % (method, pattern, scope))
        if guard is not None and guard not in GUARDS:
            raise ValueError("%s %s: guard %r" % (method, pattern, guard))
        self.routes.append(Route(self.area, method, pattern, handler, scope, bool(mutating), guard, bool(live)))

    def bus_type(self, name, check=None, live=False):
        from floor.contract import messages
        spec = messages.MESSAGES[name]          # a KeyError: not a contract type
        if name in self.bus_types:
            raise ValueError("bus type %s declared twice" % name)
        self.bus_types[name] = (self.area, check, bool(live))
        if live:
            from floor import bus
            bus.register_type(name, sorted(spec.senders), spec.required,
                              via=spec.via[0] if len(spec.via) == 1 else spec.via, check=check)

    def emits(self, family):
        from floor.contract import kinds
        kinds.ops(family)                       # a KeyError: not a family
        if family in self.families:
            raise ValueError("family %s emitted by %s and %s" % (family, self.families[family], self.area))
        self.families[family] = self.area

    def on_accept(self, fn):
        self.hooks["accept"].append(fn)

    def on_service_accept(self, fn):
        self.hooks["service_accept"].append(fn)

    def on_box_down(self, fn):
        self.hooks["box_down"].append(fn)

    def recover(self, fn):
        self.hooks["recover"].append(fn)

    def on_start(self, fn):
        self.hooks["start"].append(fn)


REG = None


def build(areas=AREAS):
    """A Registry with every module in AREAS registered (the test's fresh one)."""
    reg = Registry()
    for name in areas:
        mod = importlib.import_module("floor." + name)
        reg.area = name
        mod.register(reg)
    reg.area = ""
    return reg


def load():
    """Register every area, once per process."""
    global REG
    if REG is None:
        REG = build()
    return REG


def _reg():
    return REG if REG is not None else Registry()


def accept_hooks():
    return list(_reg().hooks["accept"])


def service_hooks():
    return list(_reg().hooks["service_accept"])


def box_down_hooks():
    return list(_reg().hooks["box_down"])


def recoveries():
    return list(_reg().hooks["recover"])


def starts():
    return list(_reg().hooks["start"])


def live_routes(reg=None):
    return [r for r in (reg or _reg()).routes if r.live]


def match(pattern, rest):
    """{name: value} when REST (the path after /api/v1/) fits PATTERN, else None."""
    want, got = pattern.split("/"), rest.split("/")
    if len(want) != len(got):
        return None
    params = {}
    for w, g in zip(want, got):
        if w.startswith("{") and w.endswith("}"):
            if not SEGMENT_RE.match(g):
                return None
            params[w[1:-1]] = g
        elif w != g:
            return None
    return params


def _fleet_uid(fid):
    """The fleet_uid of the fleet the API calls FID (lane L2c's C1)."""
    from floor import enginedb
    return enginedb.fleet_uid(None, fid)


def route(handler, method, path, query, reg=None):
    """v1_route: a live declared route answers; everything else is
    feed.route's, exactly as before L0. The child's 404 comes first, and
    nothing is resolved for a route that is not live."""
    from floor import feed
    if handler.children is None or not path.startswith(PREFIX):
        return feed.route(handler, method, path, query)
    rest = path[len(PREFIX):]
    hit = None
    for r in live_routes(reg):
        if r.method != method:
            continue
        params = match(r.pattern, rest)
        if params is not None:
            hit = (r, params)
            break
    if hit is None:
        return feed.route(handler, method, path, query)
    return _serve(handler, hit[0], hit[1], method, path, query)


def _serve(handler, r, params, method, path, query):
    from floor import world
    if r.mutating:
        why = world.csrf_refusal(handler)
        if why:
            handler.send_json(403, {"ok": False, "error": why})
            return True
    elif (handler.headers.get("Sec-Fetch-Site") or "").strip().lower() == "cross-site":
        handler.send_json(403, {"ok": False, "error": "a cross-site request is refused"})
        return True
    body = None
    if method in MUTATING:
        try:
            n = int(handler.headers.get("Content-Length") or 0)
        except ValueError:
            n = -1
        if n < 0 or n > BODY_MAX:
            handler.send_json(413 if n > BODY_MAX else 400, {"ok": False, "error": "a body of at most %d bytes"
                                                             % BODY_MAX})
            return True
        try:
            body = json.loads(handler.rfile.read(n) or b"null")
        except ValueError:
            handler.send_json(400, {"ok": False, "error": "the body is not JSON"})
            return True
    fid = params.get("fid", "")
    uid = _fleet_uid(fid) if r.scope == "fleet" else "host"
    if uid is None:
        handler.send_json(404, {"ok": False, "error": "no fleet %r on this host" % fid})
        return True
    ctx = Ctx(fid, uid, handler.actor(), method, path, params, query, body)
    status, answer = r.handler(ctx)
    handler.send_json(status, answer)
    return True


def not_live(ctx):
    """The handler of every route L0 declares: never reached, since nothing
    routes to a route that is not live."""
    raise NotImplementedError("%s %s is declared, not live" % (ctx.method, ctx.path))
