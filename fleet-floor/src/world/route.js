/* route.js (the world, #932): the floor's old addresses, read before anything
   loads (doc 09 §7.4). The front answers /f/<id>/ with /?fleet=<id> and keeps
   the old hash, so every bookmark from #870 and #930 lands here:

     #/b/<id>[/<tab>], ?fleet=<id>        open that building (and that tab)
     ?fleet=<id>#/members|repositories|credentials|host|jobs
                                          the building, then its Crew, Repos,
                                          Vault, Host or Jobs window
     #/m/<box>[/<tab>], #/member/<box>    the member's console (Settings)
     #/members … at the host              the world's own windows

   A phone (under 700 px) goes to the phone app with the same fleet and
   member. A page opened from disk says to serve it: there is no file:// mode. */
(function(){var L=window.location;
  if(L.protocol==="file:"){document.write('<p style="font:15px/1.6 sans-serif;color:#c7d4e4;background:#04070d;margin:0;padding:40px">Fleet World is served by the floor: run <code>crew floor</code> and open the address it prints.</p>');if(window.stop)window.stop();return;}
  var ID=/^[a-z][a-z0-9-]{0,29}$/,q=new URLSearchParams(L.search),f=q.get("fleet")||"",h=L.hash||"",tab="";
  if(!ID.test(f))f="";
  var b=/^#\/b\/([a-z][a-z0-9-]{0,29})(?:\/(members|repositories|credentials|host|jobs))?\/?$/.exec(h);if(b){f=b[1];tab=b[2]||"";h="";}
  var mb=/^#\/member\/([A-Za-z0-9][A-Za-z0-9._%-]*)\/?$/.exec(h);if(mb)h="#/m/"+mb[1]+"/settings";
  var t=/^#\/(members|repositories|credentials|host|jobs)\/?$/.exec(h);if(t&&f){tab=t[1];h="";}
  if(window.matchMedia&&window.matchMedia("(max-width: 700px)").matches){
    L.replace("/phone/"+(f?"?f="+f:"")+(/^#\/m\//.test(h)?h.replace(/\/(settings|live|health|size|logins|scope|logs|messages)$/,""):""));
    /* the rest of this page is swallowed as text (no script of it runs) while the phone app loads; window.stop()
       would cancel the navigation itself */
    document.write('<plaintext style="display:none">');return;}
  /* a member's address names its fleet by itself (the world finds the droid): the building is opened only for a fleet
     or a tab */
  window.FLEETWORLD_ROUTE=f&&!/^#\/m\//.test(h)?{fleet:f,tab:tab}:null;
  if(f||b||mb){q.delete("fleet");var qs=q.toString();history.replaceState(null,"",L.pathname+(qs?"?"+qs:"")+(h||""));}})();
