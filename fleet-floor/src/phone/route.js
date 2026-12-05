/* route.js (the phone, #932): the addresses the world hands a phone, read
   before the HUD runs. `/phone/#/f/<id>` and `/phone/#/f/<id>/m/<box>` become
   `?f=<id>` (the fleet, read once by app.js) and `#/m/<box>` (the member). */
(function(){var m=/^#\/f\/([a-z][a-z0-9-]{0,29})(\/m\/[^\/]+(?:\/[a-z]+)?)?\/?$/.exec(location.hash||"");
  if(m)history.replaceState(null,"",location.pathname+"?f="+m[1]+(m[2]?"#"+m[2]:""));})();
