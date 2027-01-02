"""Exercise the panel in Chromium or WebKit with a synthetic HA connection."""

import os
from pathlib import Path

from playwright.sync_api import sync_playwright

script = (
    Path(__file__).resolve().parents[1]
    / "custom_components/fritz_smart_control_plus/panel.js"
)
mock = """
const panel=document.querySelector("fritz-heat-week");
window.writes=0;
window.plugWrites=0;
window.plugReviews=0;
window.lockWrites=0;
const outlet={locks:{local:false,api:false},reason:"",revision:"r",active:true,timer:{timerMode:"disabled"},
 measurements:{power:0.625,energy:12.58,voltage:231.5,current:0.003},temperature:20.5,
 autoConfig:{modes:["standby","overload"],value:{enabled:true,type:"standby",powerThreshold:250,duration:60}},
 automatic:{enabled:true,type:"standby",watts:2.5,seconds:60},
 history:{hour:{interval:10,values:[0,1.3,1.8,null,1.6,1.2,0.625]},day:{interval:900,values:[0.02,0.03,0.06]}}};
const two="05:30-07:00, 17:00-21:30";
const plan={mon:two,tue:"-",wed:two,thu:two,fri:"06:00-08:15",sat:"08:00-11:00, 16:00-22:30",sun:"08:00-11:00",reduced:18,comfort:21.5,adaptive:false};
let next, picked = [];
window.assigned=0;
const names=["Fenster links","Balkontür <West>","SehrLangerKontaktname".repeat(4),"Fenster rechts"];
const summary=ids=>({mode:ids.length?"external":"internal",names:ids.map(i=>names[i])});
const statusOf=ids=>({revision:"test",choices:names,current:summary(ids),selected:ids,reason:""});
const comparison = uid => uid === "p" ?
 {fields:{temperature:18},summer:null,devices:[{name:"Regler B",target:"20,5 °C",changes:[]}]} :
 {fields:weekly,summer:"01.05. bis 31.08.",devices:[
 {name:"Regler A",comfort:22,reduced:18,adaptive:true,changes:["mon","tue"],previous:{mon:"06:00-08:00",tue:"10:00-12:00"},summer:"Aus"},
 {name:"Regler <B>",comfort:20,reduced:17,adaptive:false,changes:[],previous:{},summer:"01.05. bis 31.08."}]};
window.stored=0;window.activated=0;window.browsed=0;
window.regWrites=0;
const reg={revision:"demo",ready:true,choices:["Raum <A>"],current:{
 sensor:{mode:"internal",offset:-1},holiday:{periods:[]},
 summer:{enabled:true,startTime:144000,endTime:367200},boost:{enabled:false}}};
const weekly=Object.fromEntries(Object.entries(plan).slice(0,7));
panel.hass={themes:{darkMode:false},callWS:async m=>{
 switch(m.op){
 case "open":
 case "browse":{
  if(m.op==="open") window.opens=(window.opens||0)+1;
  browsed++;
  if(window.pauseBrowse) await new Promise((resolve,reject)=>{
    window.finishBrowse=resolve;window.failBrowse=reject;
  });
  if(m.tab==="firmware") return {routers:{one:"Demo"},entry:"one",view:await panel.ha.callWS({op:"firmware"})};
  const list=await panel.ha.callWS({op:{plan:"rooms",regulator:"rooms",windows:"rooms",plugs:"plugs",templates:"templates"}[m.tab]});
  const uid=m.uid in list?m.uid:Object.keys(list)[0];
  const item=await panel.ha.callWS({op:{plan:"read",regulator:"regulator_read",windows:"window_read",plugs:"plug_read",templates:"template"}[m.tab],uid,name:list[uid]});
  const related=m.tab==="plan" && uid==="a"?{windows:statusOf(picked),regulator:structuredClone(reg)}:{};
  const view={list,uid,item,related};
  return m.op==="open"?{routers:{one:"Demo"},entry:"one",view}:view;
 }
 case "library_source":return {fields:{...weekly,summerStart:"01.05.",summerEnd:"31.08."},revision:"wk"};
 case "library_review":{
   const d=m.draft;
   if(!m.uid||!m.name||!d.title||(d.kind==="week"&&m.revision!=="wk")||(["copy","rename"].includes(d.kind)&&m.revision!=="v1"))throw Error();
   window.lastDraft=d;
   return {ticket:"new",library:{...d,rooms:Object.values(d.rooms||{a:"Raum A"}),fields:d.fields||(d.kind==="fixed"?{temperature:d.temperature}:weekly),summerAction:d.kind==="week"}};
 }
 case "library_commit":if(m.ticket!=="new"||m.confirm!==true||m.draft||m.uid)throw Error();window.created=(window.created||0)+1;return {verified:true,uid:"t"};
 case "regulator_read":return structuredClone(reg);
 case "regulator_review":{
    if(m.uid!=="a"||m.name!=="Badezimmer"||m.revision!=="demo")throw Error();
    next=structuredClone(m.draft);
    const kind=Object.keys(next)[0];
    return {ticket:"reg",kind,before:reg.current[kind],after:next[kind]};
 }
 case "regulator_commit":{
    if(m.ticket!=="reg"||m.confirm!==true||m.draft)throw Error();
    regWrites++;
    if(next.boost){reg.ready=false;reg.reason="boost";reg.current.boost={enabled:true,endTime:1800000000}}
    else if(next.holiday?.periods.length===0)reg.current.holiday={periods:[]};
    else Object.assign(reg.current,next);
    return structuredClone(reg);
 }
 case "firmware":return [
 {name:"Test <A>",model:"Steckdose",version:"04.01",available:true,connected:true},
 {name:"LangerName".repeat(12),model:"Demo",version:null,available:null,connected:false},
 {name:"Test B",model:"Regler",version:"05.99",available:false,connected:true}];
 case "routers":throw Error("unexpected second request");
 case "plugs":return {one:"Demo <A>",two:"UngewöhnlichLangerName".repeat(4)};
 case "plug_read":return structuredClone(m.uid==="one"?outlet:{...outlet,reason:"locked",locks:{local:true,api:true}});
 case "lock_review":{
   if(m.type!=="fritz_smart_control_plus/plug_locks"||m.uid!=="one"||m.revision!=="r"||Object.keys(m.draft).sort().join()!=="api,local")throw Error();
   next=structuredClone(m.draft);
   return {ticket:"key",name:m.name,locks:true,before:outlet.locks,after:next,active:outlet.active};
 }
 case "lock_commit":{
   if(m.type!=="fritz_smart_control_plus/plug_locks"||m.uid!=="one"||m.ticket!=="key"||!m.confirm||m.draft)throw Error();
   lockWrites++;outlet.locks=next;outlet.reason=next.api?"locked":"";
   return structuredClone(outlet);
 }
 case "plug_review":{
   plugReviews++;
   if(m.uid!=="one"||m.name!=="Demo <A>"||m.revision!=="r")throw Error();
   next=structuredClone(m.draft);
   const k=Object.keys(next)[0];
   return {ticket:"socket",before:{[k]:k==="autoRule"?outlet.autoConfig.value:outlet[k]},after:next};
 }
 case "plug_commit":if(m.ticket!=="socket"||m.confirm!==true||m.draft)throw Error();plugWrites++;if(next.autoRule){outlet.autoConfig.value=next.autoRule;outlet.automatic={...next.autoRule,watts:next.autoRule.powerThreshold/100,seconds:next.autoRule.duration}}else Object.assign(outlet,next);return structuredClone(outlet);
 case "rooms":return {a:"Badezimmer",b:"Ein langer Name zum Prüfen der Zeilenumbrüche"};
 case "window_read":window.windowReads=(window.windowReads||0)+1;return m.uid==="b"?{...statusOf([0]),reason:"offline"}:statusOf(picked);
 case "window_review":if(m.uid!=="a"||m.revision!=="test"||m.draft.mode!==summary(m.draft.selected).mode)throw Error();next=m.draft.selected;return {ticket:"contacts",before:summary(picked),after:summary(next)};
 case "window_commit":if(m.ticket!=="contacts"||m.confirm!==true||m.draft)throw Error();assigned++;picked=next;return statusOf(picked);
 case "read":
   if(m.uid==="b" && window.pauseRoom) await new Promise(resolve=>{window.finishRoom=resolve});
   return {...plan,adaptive:m.uid==="b"?null:false};
 case "review":
   if(window.pauseReview) await new Promise(resolve=>{window.finishReview=resolve});
   next=m.draft;return {ticket:"ok",before:plan,after:next};
 case "commit":if(m.ticket!=="ok"||m.confirm!==true)throw Error();writes++;return next;
 case "templates":return {t:"Freier Tag",p:"Festtemperatur",u:"Unvollständig"};
 case "template":if(m.uid==="u") return {name:"Test", rooms:["X".repeat(90)],limited:true,actions:["thermostatTimetable"]};return {...(m.uid==="t"?{name:"Freier Tag",times:plan,editable:{...weekly,summerStart:"01.05.",summerEnd:"31.08."},revision:"v1",limited:false,actions:["thermostatOnOff","thermostatTimetable"],summer:"01.05. bis 31.08.",reason:null,presets:[{comfort:21,reduced:16},{}]}:{name:"Festtemperatur",setting:"18 °C",editable:{temperature:18},revision:"v2"}),rooms:["Beispiel A","<b>Text</b>"]};
 case "template_review":if(!m.revision || m.name!==(m.uid==="t"?"Freier Tag":"Festtemperatur"))throw Error();return {ticket:"storage",before:m.base,after:m.draft};
 case "template_commit":if(m.ticket!=="storage"||!m.confirm)throw Error();stored++;return {verified:true};
 case "template_compare":if(!m.revision || m.confirm || m.ticket)throw Error();return comparison(m.uid);
 case "activate_review":return {ticket:"explicit",activation:comparison(m.uid)};
 case "activate_commit":if(m.ticket!=="explicit"||!m.confirm)throw Error();activated++;return {verified:true};
 default:throw Error()
 }
}};
"""


def test(browser, width, height):
    page = browser.new_page(
        viewport={"width": width, "height": height}, has_touch=width < 600
    )
    page.set_default_timeout(10000)
    errors = []
    page.on("pageerror", lambda e: errors.append(str(e)))
    page.set_content(
        "<style>body{margin:0}fritz-heat-week{height:100dvh}</style><fritz-heat-week></fritz-heat-week>"
    )
    page.add_script_tag(path=str(script))
    page.add_script_tag(content=mock)

    def click(a):
        page.locator(f'[data-a="{a}"]').click()

    def check():
        assert page.locator("header h1").inner_text() == "Smart Control+"
        assert page.locator("main").evaluate("e=>e.scrollWidth<=e.clientWidth+1")
        assert page.evaluate("writes") == 0

    page.locator("#edit").wait_for()
    assert page.locator('[data-a="plan"]').inner_text() == "Thermostate"
    # Keep text out of the custom arrow on half-degree values and times.
    assert page.locator(".prefs select, #edit .range select").evaluate_all(
        """fields => fields.length === 6 && fields.every(s => {
            const css = getComputedStyle(s);
            return parseFloat(css.paddingRight) >= 24 && s.clientWidth >= 82;
        })"""
    )
    if width < 600:
        assert page.locator(".tabs").evaluate("e => e.offsetHeight <= 104")
        assert page.locator(".tabs button").evaluate_all(
            "bs => bs.every(b => b.offsetHeight >= 44)"
        )
    assert page.evaluate("opens===1 && browsed===1")
    check()
    if os.getenv("PANEL_SHOTS"):
        page.screenshot(path=f"/tmp/week-{width}.png")
    assert page.locator(".day").count() == 7
    click("windows")
    assert page.locator(".windows").count() == 1
    assert page.evaluate("panel.cached && !window.windowReads && browsed===1")
    click("plan")
    assert page.evaluate("panel.cached && browsed===1")
    page.evaluate("window.pauseBrowse=true")
    click("regulator")
    assert page.evaluate("panel.cached && panel.busy && browsed===2")
    assert "Wird aktualisiert" in page.locator("main").inner_text()
    assert page.locator('[data-a="editReg-boost"]').is_disabled()
    click("weekView")
    click("regulator")
    assert page.evaluate("browsed") == 2
    page.evaluate("window.pauseBrowse=false; window.finishBrowse()")
    page.wait_for_function("!panel.busy")
    assert page.evaluate("!panel.cached && browsed===2 && !panel.reads.size")
    assert page.locator(".regGrid section").count() == 4
    assert "Kein Urlaub eingetragen" in page.locator(".regGrid").inner_text()
    page.evaluate("""() => {
        const p = document.querySelector("fritz-heat-week");
        window.savedReg = p.regulator;
        p.regulator = {...p.regulator, current:{...p.regulator.current,sensor:null},
          sensorInfo:{reason:"unlisted",name:"Probe <West>"},choices:[]};
        p.render();
    }""")
    assert "Extern · Probe <West>" in page.locator(".regGrid").inner_text()
    assert "fehlt in der Auswahlliste" in page.locator(".regGrid").inner_text()
    assert page.locator('[data-a="editReg-sensor"]').count() == 0
    assert page.locator('[data-a="editReg-summer"]').count() == 1
    check()
    page.evaluate("""() => {
        const p = document.querySelector("fritz-heat-week");
        p.regulator = window.savedReg; p.render();
    }""")
    check()
    click("editReg-sensor")
    page.locator('[data-key="source"]').select_option("0")
    click("review")
    assert "Extern · Raum <A>" in page.locator("dialog").inner_text()
    assert page.locator("dialog").evaluate("e=>e.scrollWidth<=e.clientWidth+1")
    click("cancel")
    assert page.evaluate("regWrites") == 0
    click("review")
    click("commit")
    assert page.evaluate("regWrites") == 1
    click("editReg-sensor")
    page.locator('[data-key="source"]').select_option("internal")
    page.locator('[data-key="offset"]').select_option("-2.5")
    click("review")
    assert "-2,5 °C" in page.locator("dialog").inner_text()
    click("cancel")
    for offset in ("0.5", "0"):
        page.locator('[data-key="offset"]').select_option(offset)
        click("review")
        assert page.evaluate("next") == {
            "sensor": {"mode": "internal", "offset": float(offset)}
        }
        click("commit")
        if offset == "0.5":
            click("editReg-sensor")
    assert page.evaluate("regWrites") == 3
    click("editReg-holiday")
    click("addTrip")
    assert page.locator('[data-a="review"]').is_disabled()
    for key, value in [
        ("startTime-date", "1440"),
        ("startTime-hour", "120"),
        ("endTime-date", "4320"),
    ]:
        page.locator(f'[data-key="period-0-{key}"]').select_option(value)
    page.locator('[data-key="temp"]').select_option("15.5")
    check()
    if os.getenv("PANEL_SHOTS"):
        page.screenshot(path=f"/tmp/reg-{width}.png")
    click("review")
    assert "02.01. 02:00" in page.locator("dialog").inner_text()
    click("cancel")
    click("removeTrip-0")
    assert page.locator('[data-a="review"]').is_disabled()
    click("addTrip")
    for i, start in enumerate((35, 283)):
        if i:
            click("addTrip")
        for field, day in (("startTime", start), ("endTime", start + 1)):
            page.locator(f'[data-key="period-{i}-{field}-date"]').select_option(
                str(day * 1440)
            )
    page.locator('[data-key="temp"]').select_option("18")
    click("review")
    assert len(page.evaluate("next.holiday.periods")) == 2
    click("commit")
    click("editReg-holiday")
    click("removeTrip-0")
    click("removeTrip-0")
    click("review")
    assert page.evaluate("next.holiday") == {
        "periods": [], "temperature": {"mode": "temperature", "celsius": 18}
    }
    click("commit")
    assert "Kein Urlaub eingetragen" in page.locator(".regGrid").inner_text()
    click("editReg-holiday")
    click("addTrip")
    assert page.locator('[data-key="temp"]').input_value() == "16"
    click("undoReg")
    assert page.evaluate("regWrites") == 5
    click("editReg-summer")
    page.locator('[data-key="enabled"]').select_option("no")
    click("review")
    assert "Aus" in page.locator("dialog").inner_text()
    click("cancel")
    click("undoReg")
    click("editReg-boost")
    page.locator('[data-key="minutes"]').select_option("20")
    click("review")
    assert "20 Minuten" in page.locator("dialog").inner_text()
    click("commit")
    assert page.evaluate("regWrites") == 6
    assert "Boost aktiv" in page.locator("main").inner_text()
    assert page.locator('[data-a="editReg-boost"]').count() == 0
    page.evaluate("""() => {
        reg.ready = true;
        reg.reason = "";
        reg.current.boost = {enabled: false, endTime: null};
    }""")
    click("reload")
    assert page.locator('[data-a="editReg-boost"]').is_enabled()
    assert "Boost aktiv" not in page.locator("main").inner_text()
    assert page.evaluate("regWrites") == 6
    check()
    click("weekView")
    check()
    click("day-1")
    click("add")
    page.locator('[data-key="period-0-0"]').select_option("22")
    click("add")
    click("copy")
    click("toggle-2")
    click("toggle-3")
    click("transfer")
    check()
    assert "05:30" in page.locator('[data-a="day-2"]').inner_text()
    page.locator('[data-key="adaptive"]').check()
    page.locator('[data-key="comfort"]').select_option("22")
    page.evaluate("window.pauseReview=true")
    click("review")
    assert page.locator('[data-a="firmware"]').is_disabled()
    assert page.locator('[data-a="reload"]').is_disabled()
    page.evaluate("window.pauseReview=false; window.finishReview()")
    assert "Donnerstag" in page.locator("dialog").inner_text()
    click("cancel")
    check()
    click("review")
    click("commit")
    assert page.evaluate("writes") == 1
    page.evaluate("writes=0")
    page.evaluate("window.pauseRoom=true")
    picker = page.locator('[data-key="item"]')
    picker.select_option("b")
    assert picker.is_enabled()
    picker.select_option("a")
    page.evaluate("window.pauseRoom=false; window.finishRoom()")
    page.wait_for_function("!panel.reads.size && !panel.busy")
    assert picker.input_value() == "a"
    assert page.locator('[data-key="adaptive"]').count() == 1
    picker.select_option("b")
    assert page.locator('[data-key="adaptive"]').count() == 0
    check()
    click("windows")
    assert page.locator('[data-key="item"]').input_value() == "b"
    assert "offline" in page.locator(".windows").inner_text()
    assert page.locator('[data-a="review"]').count() == 0
    page.locator('[data-key="item"]').select_option("a")
    page.locator('[data-key="external"]').click()
    assert page.locator('[data-a="review"]').is_disabled()
    for i in [1, 0]:
        page.locator(f'[data-key="contact-{i}"]').click()
    check()
    page.locator('[data-key="internal"]').click()
    assert page.locator('[data-a="review"]').is_disabled()
    page.locator('[data-key="external"]').click()
    assert page.locator(".contacts input:checked").count() == 2
    assert page.locator(".windows").evaluate("e=>e.scrollWidth<=e.clientWidth+1")
    assert page.locator(".tabs button").evaluate_all(
        "bs=>bs.every(b=>b.scrollWidth<=b.clientWidth+1)"
    )
    if os.getenv("PANEL_SHOTS"):
        page.screenshot(path=f"/tmp/window-{width}.png", full_page=True)
    click("review")
    dialog = page.locator("dialog")
    assert "Balkontür <West>" in dialog.inner_text()
    assert "Interne Erkennung" in dialog.inner_text()
    assert dialog.evaluate("e=>e.scrollWidth<=e.clientWidth+1")
    click("cancel")
    assert page.evaluate("assigned") == 0
    click("review")
    click("commit")
    assert page.evaluate("assigned") == 1
    assert "gespeichert" in page.locator(".windows").inner_text()
    assert page.locator('[data-a="review"]').is_disabled()
    page.locator('[data-key="internal"]').click()
    click("review")
    assert "Fenster links" in dialog.inner_text()
    click("commit")
    assert page.evaluate("assigned") == 2
    assert page.locator(".contacts").count() == 0
    page.evaluate("picked = [0, 2, 3]")
    click("reload")
    contacts = page.locator(".contacts input")
    for selected in ([0, 1, 2, 3], [0, 2, 3]):
        contacts.nth(1).click()
        click("review")
        assert page.evaluate("next") == selected
        click("commit")
        click("reload")
        assert page.evaluate("picked") == selected
        assert [i for i in range(4) if contacts.nth(i).is_checked()] == selected
        assert page.locator('[data-a="review"]').is_disabled()
        check()
    assert page.evaluate("assigned") == 4
    check()
    click("templates")
    check()
    assert page.get_by_text("<b>Text</b>", exact=True).count() == 1
    assert page.get_by_text("Vorlage bearbeiten", exact=True).count() == 1
    click("compare")
    assert dialog.locator('[data-a="commit"]').count() == 0
    assert "06:00–08:00" in dialog.inner_text()
    assert "05:30–07:00 · 17:00–21:30" in dialog.inner_text()
    assert "Ganztägig Eco" in dialog.inner_text()
    assert "Wochenzeiten unverändert" in dialog.inner_text()
    assert "Regler <B>" in dialog.inner_text()
    assert "Adaptiv ein" in dialog.inner_text()
    assert dialog.evaluate("e=>e.scrollWidth<=e.clientWidth+1")
    if os.getenv("PANEL_SHOTS"):
        page.screenshot(path=f"/tmp/comparison-{width}.png")
    click("cancel")
    assert page.evaluate("activated+stored") == 0
    click("activate")
    assert "01.05. bis 31.08." in page.locator("dialog").inner_text()
    assert "Regler A" in page.locator("dialog").inner_text()
    click("cancel")
    assert page.evaluate("activated") == 0
    click("activate")
    click("commit")
    assert page.evaluate("activated") == 1
    assert "01.05. bis 31.08." in page.locator("main").inner_text()
    assert "Komfort 21 °C" in page.locator("main").inner_text()
    assert "32 Std. 45 Min." in page.locator("main").inner_text()
    assert "applyType" not in page.locator("main").inner_text()
    assert page.locator(".day").count() == 7
    click("editTemplate")
    assert page.locator('[data-key="comfort"]').count() == 0
    page.locator('[data-key="period-0-1"]').select_option("25")
    page.locator('[data-key="summerEnd"]').select_option("30.09.")
    click("copy")
    click("toggle-1")
    click("transfer")
    click("review")
    assert "30.09." in page.locator("dialog").inner_text()
    assert "Dienstag" in page.locator("dialog").inner_text()
    assert "nicht angewendet" in page.locator("dialog").inner_text()
    click("cancel")
    assert page.evaluate("stored") == 0
    click("review")
    click("commit")
    assert page.evaluate("stored") == 1
    check()
    page.locator('[data-key="item"]').select_option("p")
    click("compare")
    assert "20,5 °C" in dialog.inner_text() and "18 °C" in dialog.inner_text()
    assert "Sommerbetrieb" not in dialog.inner_text()
    assert not dialog.locator('[data-a="commit"]').count()
    click("cancel")
    assert "18 °C" in page.locator("main").inner_text()
    check()
    click("editTemplate")
    page.locator('[data-key="temperature"]').select_option("19.5")
    click("review")
    assert "19,5" in page.locator("dialog").inner_text()
    click("commit")
    assert page.evaluate("stored") == 2
    check()
    page.locator('[data-key="item"]').select_option("u")
    assert page.locator('[data-a="editTemplate"]').count() == 0
    assert not page.locator('[data-a="compare"]').count()
    assert "Zeiten nicht eindeutig" in page.locator("main").inner_text()
    assert page.locator(".day").count() == 0
    assert "18 °C" not in page.locator("main").inner_text()
    check()
    assert page.evaluate("activated") == 1
    click("plugs")
    assert "0,625 W" in page.locator(".meters").inner_text()
    assert page.locator(".powerPlot rect").count() == 6
    assert "Demo <A>" in page.locator(".plugs h2").first.inner_text()
    if os.getenv("PANEL_SHOTS"):
        page.screenshot(path=f"/tmp/plug-{width}.png")
    check()
    page.locator('[data-key="periodPlug"]').select_option("day")
    assert page.locator(".powerPlot rect").count() == 3
    local = page.locator('[data-key="lock-local"]')
    api_lock = page.locator('[data-key="lock-api"]')
    local.check()
    api_lock.check()
    assert page.locator('[data-a="switchPlug"]').is_disabled()
    assert page.locator('[data-key="timerMode"]').count() == 0
    click("reviewLocks")
    assert page.locator("dialog").inner_text().count("Frei → Gesperrt") == 2
    assert "bleibt Ein" in page.locator("dialog").inner_text()
    if os.getenv("PANEL_SHOTS"):
        page.screenshot(path=f"/tmp/locks-{width}.png")
    click("cancel")
    assert page.evaluate("lockWrites") == 0
    click("discardLocks")
    assert not local.is_checked() and not api_lock.is_checked()
    for desired in (True, False):
        local.set_checked(desired)
        api_lock.set_checked(desired)
        click("reviewLocks")
        click("commit")
        assert api_lock.is_checked() == desired
        assert page.locator('[data-a="switchPlug"]').count() == int(not desired)
        check()
    assert page.evaluate("lockWrites") == 2 and page.evaluate("plugWrites") == 0
    click("switchPlug")
    assert "Jetzt ausschalten" in page.locator("dialog").inner_text()
    click("cancel")
    assert page.evaluate("plugWrites") == 0
    click("switchPlug")
    click("commit")
    assert page.evaluate("plugWrites") == 1
    assert "Einschalten" in page.locator(".plugs").inner_text()
    page.locator('[data-key="timerMode"]').select_option("weekly")
    assert api_lock.is_disabled()

    def reject_timer(message=None):
        reviews = page.evaluate("plugReviews")
        click("review")
        assert page.evaluate("plugReviews") == reviews
        assert not page.locator("dialog").count()
        if message:
            error = page.locator(".timerError")
            assert error.is_visible() and message in error.inner_text()
        else:
            assert page.locator(".plugs input:invalid").count() == 1
        check()

    reject_timer("Einschaltzeit")
    click("addEvent")
    click("addEvent")
    page.locator('[data-key="at-1"]').fill("08:00")
    reject_timer("Montag um 08:00 Uhr ist doppelt belegt")
    page.locator('[data-key="at-1"]').fill("09:00")
    click("addEvent")
    page.locator('[data-key="weekday-2"]').select_option("6")
    reject_timer("Sonntag um 10:00 Uhr und Montag um 08:00 Uhr")
    click("removeEvent-2")
    page.locator('[data-key="weekday-1"]').select_option("2")
    page.locator('[data-key="at-1"]').fill("21:17")
    page.locator('[data-key="at-1"]').blur()
    assert page.locator('[data-a="switchPlug"]').is_disabled()
    check()
    click("review")
    assert "Mittwoch · 21:17 · Aus" in page.locator("dialog").inner_text()
    click("commit")
    assert page.evaluate("plugWrites") == 2
    click("removeEvent-0")
    click("discardPlug")
    assert page.locator(".event").count() == 2
    page.locator('[data-key="timerMode"]').select_option("countdown")
    for bad in ("", "0", "60001", "1.5"):
        page.locator('[data-key="minutes"]').fill(bad)
        reject_timer()
    page.locator('[data-key="minutes"]').fill("15")
    page.locator('[data-key="minutes"]').blur()
    click("review")
    assert "15 Min." in page.locator("dialog").inner_text()
    click("commit")
    assert page.evaluate("plugWrites") == 3
    click("editAuto")
    assert page.locator('[data-a="switchPlug"]').is_disabled()
    threshold = page.locator('[data-key="auto-powerThreshold"]')
    threshold.fill("35.267")
    threshold.blur()
    page.locator('[data-key="auto-type"]').select_option("overload")
    assert threshold.input_value() == "35.267"
    click("reviewAuto")
    assert not page.locator("dialog").count()
    page.locator('[data-key="auto-powerThreshold"]').fill("35.26")
    page.locator('[data-key="auto-duration"]').fill("25")
    click("reviewAuto")
    assert not page.locator("dialog").count()
    page.locator('[data-key="auto-duration"]').fill("40")
    click("reviewAuto")
    assert "Überlast über 35,26 W für 40 s" in page.locator("dialog").inner_text()
    click("cancel")
    assert page.evaluate("plugWrites") == 3
    click("reviewAuto")
    click("commit")
    assert page.evaluate("plugWrites") == 4
    check()
    page.locator('[data-key="timerMode"]').select_option("daily")
    page.locator('[data-key="daily-turnOn"]').fill("20:00")
    reject_timer("unterschiedliche Uhrzeiten")
    page.locator('[data-key="daily-turnOn"]').fill("23:45")
    page.locator('[data-key="daily-turnOff"]').fill("00:10")
    click("review")
    assert "00:10 am Folgetag" in page.locator("dialog").inner_text()
    click("commit")
    page.locator('[data-key="timerMode"]').select_option("rhythmic")
    page.locator('[data-key="rhythm-onTime"]').fill("721")
    reject_timer()
    page.locator('[data-key="rhythm-onTime"]').fill("15")
    click("review")
    assert "15 Min. ein" in page.locator("dialog").inner_text()
    click("commit")
    check()
    # A disabled timer can still have three stored plans in the box. Reopen
    # the editor and verify that none of them leaks into a fresh draft.
    mode = page.locator('[data-key="timerMode"]')
    mode.select_option("disabled")
    click("review")
    assert page.evaluate("next") == {"timer": {"timerMode": "disabled"}}
    page.evaluate('outlet.retainedPlans = ["daily", "weekly", "rhythmic"]')
    click("commit")
    click("refreshPlug")
    assert mode.input_value() == "disabled"
    assert page.locator('[data-a="review"]').is_disabled()
    for selected, settings in (
        ("countdown", {"mode": "turnOff", "time": 30}),
        ("rhythmic", {"onTime": 30, "offTime": 30}),
    ):
        mode.select_option(selected)
        click("review")
        assert page.evaluate("next") == {
            "timer": {"timerMode": selected, selected: settings}
        }
        click("cancel")
        click("discardPlug")
        assert mode.input_value() == "disabled"
        assert page.evaluate("plugWrites") == 7
        check()
    for status, note in (
        ("missing", "keine Zeitplandaten"),
        ("additional", "zusätzliche Einstellungen"),
        ("invalid", "unvollständig"),
        ("unsupported", "nur in der FRITZ!Box"),
    ):
        page.evaluate("s=>{outlet.timer=null;outlet.timerInfo={status:s}}", status)
        click("refreshPlug")
        assert note in page.locator(".plugs").inner_text()
        assert page.locator('[data-key="timerMode"]').count() == 0
        assert page.locator('[data-a="switchPlug"]').is_enabled()
        check()
    assert page.evaluate("plugWrites") == 7
    page.evaluate("""() => {
        outlet.automatic = {enabled:false};
        outlet.autoConfig.value = {enabled:false,type:"standby"};
    }""")
    click("refreshPlug")
    click("editAuto")
    page.locator('[data-key="auto-type"]').select_option("standby")
    duration = page.locator('[data-key="auto-duration"]')
    assert threshold.input_value() == duration.input_value() == ""
    click("reviewAuto")
    assert not page.locator("dialog").count()
    threshold.fill("2.55")
    click("reviewAuto")
    assert not page.locator("dialog").count()
    duration.fill("30")
    click("reviewAuto")
    assert "Standby unter 2,55 W für 30 s" in page.locator("dialog").inner_text()
    click("cancel")
    click("discardAuto")
    assert page.evaluate("plugWrites") == 7
    page.evaluate("""() => {
        outlet.timerInfo = {status:"additional",mode:"disabled",fields:["weekly"]};
    }""")
    click("refreshPlug")
    assert "Zeitschaltung ist aus" in page.locator(".plugs").inner_text()
    assert page.locator('[data-key="timerMode"]').count() == 0
    assert page.locator('[data-a="switchPlug"]').is_enabled()
    check()
    page.evaluate("""() => {
        outlet.timerInfo = {status:"additional",mode:"disabled",fields:["astronomic"]};
        outlet.automatic = {enabled:false};
        outlet.autoConfig = null;
    }""")
    click("refreshPlug")
    assert "Sonnenaufgang" in page.locator(".plugs").inner_text()
    assert page.locator('[data-a="editAuto"]').count() == 0
    assert page.locator('[data-key="timerMode"]').count() == 0
    assert page.locator('[data-a="switchPlug"]').is_enabled()
    check()
    page.locator('[data-key="item"]').select_option("two")
    assert page.locator('[data-a="switchPlug"]').count() == 0
    assert page.locator('[data-key="timerMode"]').count() == 0
    check()
    click("plan")
    assert page.locator(".day").count() == 7
    check()
    click("firmware")
    assert page.locator(".inventory li").count() == 3
    assert "Test <A>" in page.locator(".inventory").inner_text()
    assert "Update-Info fehlt" in page.locator(".inventory").inner_text()
    assert "1 mit Update" in page.locator(".inventory").inner_text()
    assert page.locator('[data-key="item"]').count() == 0
    check()
    if os.getenv("PANEL_SHOTS"):
        page.screenshot(path=f"/tmp/firmware-{width}.png")
    click("refreshFirmware")
    assert page.locator(".inventory li").count() == 3
    click("plan")
    assert page.locator(".day").count() == 7
    check()
    click("saveWeek")
    title = page.locator('[data-key="title"]')
    title.fill("Freier Tag <A>")
    click("day-1")
    click("add")
    check()
    click("review")
    assert "Freier Tag <A>" in dialog.inner_text()
    assert "01.05. bis 31.08." in dialog.inner_text()
    assert page.evaluate("lastDraft.fields.tue") != "-"
    assert dialog.evaluate("e=>e.scrollWidth<=e.clientWidth+1")
    click("cancel")
    click("review")
    click("commit")
    assert "Keine Aktivierung" in page.locator("main").inner_text()
    click("newFixed")
    title.fill("Frostfrei")
    assert page.locator('[data-a="review"]').is_disabled()
    page.locator('[data-key="member-0"]').click()
    page.locator('[data-key="member-1"]').click()
    page.locator('[data-key="libraryTemp"]').select_option("16.5")
    check()
    click("review")
    assert "16,5 °C" in dialog.inner_text()
    assert page.evaluate("Object.keys(lastDraft.rooms).length") == 2
    click("commit")
    for action, kind in [("copyTemplate", "copy"), ("renameTemplate", "rename")]:
        click(action)
        title.fill("Winter")
        click("review")
        assert page.evaluate("lastDraft.kind") == kind
        click("commit")
    assert page.evaluate("created") == 4
    click("newWeekly")
    click("fromRoom-0")
    assert page.locator(".day").count() == 7
    page.once("dialog", lambda d: d.accept())
    click("exitLibrary")
    click("plan")
    # Returning to a recently opened plan reuses its details, unless forced.
    before = page.evaluate("browsed")
    click("firmware")
    click("plan")
    assert page.evaluate("browsed") == before
    assert "Zum Aktualisieren" in page.locator("main").inner_text()
    click("reload")
    assert page.evaluate("browsed") == before + 1
    click("firmware")
    page.evaluate("""() => {
        for(const v of panel.cache.values()) v.at-=20000;
        window.pauseBrowse=true;
    }""")
    click("plan")
    assert page.locator(".day").count() == 7
    assert "Wird aktualisiert" in page.locator("main").inner_text()
    assert page.locator('[data-a="day-1"]').is_disabled()
    assert page.locator('[data-key="item"]').is_disabled()
    assert page.locator('[data-a="firmware"]').is_enabled()
    click("firmware")
    page.evaluate("window.finishBrowse()")
    page.wait_for_function("!panel.busy")
    assert page.locator('.tabs [aria-pressed="true"]').inner_text() == "Firmware"
    assert page.locator(".day").count() == 0
    click("plan")
    click("firmware")
    page.evaluate("window.failBrowse(new Error('late'))")
    assert page.locator('[role="alert"]').count() == 0
    assert page.locator(".inventory").count() == 1
    click("plan")
    page.evaluate("window.failBrowse(new Error('offline'))")
    # A new read after the failed refresh must work without the old cache.
    page.locator('[role="alert"]').wait_for()
    assert page.evaluate("panel.cache.size") == 0
    page.evaluate("window.pauseBrowse=false")
    click("reload")
    assert page.locator(".day").count() == 7
    # Switch users with an old preview in flight. Its ticket must stay hidden.
    page.evaluate("window.pauseReview=true")
    page.locator('[data-key="comfort"]').select_option("22")
    click("review")
    page.evaluate("""() => {
        window.pauseBrowse=true;
        panel.hass={...panel.ha, user:{id:"other"}};
        window.finishReview();
    }""")
    assert page.locator("dialog").count() == 0
    assert page.locator('[data-a="reload"]').is_disabled()
    page.evaluate("window.failBrowse(new Error('offline'))")
    page.locator('[role="alert"]').wait_for()
    assert page.locator(".day").count() == 0
    assert page.evaluate("panel.cache.size") == 0
    assert not errors, errors
    page.close()


if __name__ == "__main__":
    with sync_playwright() as pw:
        browser = (
            pw.webkit.launch()
            if os.getenv("WEBKIT")
            else pw.chromium.launch(
                executable_path=os.getenv("CHROMIUM"), args=["--no-sandbox"]
            )
        )
        for size in [(390, 844), (320, 640), (768, 1024), (1024, 768), (1440, 960)]:
            test(browser, *size)
            print("OK", size)
        browser.close()
