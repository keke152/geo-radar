/* One calendar for local reports, regardless of the browser's time zone. */
window.WorkspaceDay = (() => {
  const calendar = new Intl.DateTimeFormat('en-CA', {
    timeZone: 'Asia/Shanghai', year: 'numeric', month: '2-digit', day: '2-digit',
  });
  function today() {
    const parts = calendar.formatToParts(new Date());
    return ['year', 'month', 'day'].map(type => parts.find(part => part.type === type).value).join('-');
  }

  let day = today();
  let timer;
  const listeners = new Set();
  function schedule() {
    clearTimeout(timer);
    const midnight = Date.parse(day + 'T00:00:00+08:00') + 86400000;
    timer = setTimeout(() => {
      timer = null;
      check();
    }, Math.max(50, midnight - Date.now()));
  }
  function check() {
    const current = today();
    if (current === day) {
      if (!timer) schedule();
      return;
    }
    day = current;
    schedule();
    for (const listener of listeners) listener(current);
  }

  // A manual date belongs to the current visit. Reopening starts in today mode.
  function bind(input, back, refresh) {
    let following = true;
    function reset() {
      following = true;
      input.value = today();
      back.hidden = true;
    }
    input.addEventListener('change', () => {
      following = input.value === today();
      back.hidden = following;
      refresh();
    });
    back.addEventListener('click', () => {
      reset();
      refresh();
    });
    listeners.add(current => {
      if (!following && input.value !== current) return;
      reset();
      refresh();
    });
    reset();
    return reset;
  }

  window.addEventListener('focus', check);
  window.addEventListener('pageshow', check);
  document.addEventListener('visibilitychange', () => { if (!document.hidden) check(); });
  schedule();
  return {today, check, bind};
})();
