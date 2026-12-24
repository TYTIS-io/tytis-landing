// Tiny helper: keeps the page in step with a component's state.
class DCLogic {
  constructor(props) { this.props = props; }
  setState(next) { Object.assign(this.state, next); this.render && this.render(); }
}
function start(Component) {
  const page = new Component({});
  const all = (name) => [...document.querySelectorAll('[' + name + ']')];
  const texts = all('data-text'), ifs = all('data-if'), bound = [];
  document.querySelectorAll('*').forEach((el) => [...el.attributes].forEach((a) => {
    if (a.name.startsWith('data-bind-')) bound.push([el, a.name.slice(10), a.value]);
  }));
  let v;
  page.render = () => {
    v = page.renderVals();
    ifs.forEach((el) => { el.style.display = v[el.dataset.if] ? 'contents' : 'none'; });
    texts.forEach((el) => { el.textContent = v[el.dataset.text]; });
    bound.forEach(([el, name, tpl]) => {
      const one = tpl.match(/^\{\{ (\w+) \}\}$/), val = tpl.replace(/\{\{ (\w+) \}\}/g, (_, k) => v[k]);
      if (one && typeof v[one[1]] === 'boolean') { el[name] = v[one[1]]; return; }
      if (name === 'value') { if (el.value !== val) el.value = val; return; }
      if (el.getAttribute(name) !== val) el.setAttribute(name, val);
    });
  };
  all('data-on').forEach((el) => { const [type, key] = el.dataset.on.split(':'); el.addEventListener(type, (e) => v[key](e)); });
  page.render();
  page.componentDidMount && page.componentDidMount();
}
