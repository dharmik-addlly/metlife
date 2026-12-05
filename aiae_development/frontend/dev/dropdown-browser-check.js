// Run on a loaded lifecycle review page with Version history:
// agent-browser --session <session> eval --stdin < dev/dropdown-browser-check.js
(async () => {
  const pause = () => new Promise((resolve) => setTimeout(resolve, 80));
  const assert = (condition, message) => { if (!condition) throw new Error(message); };
  const button = (name) => document.querySelector(`button[aria-label="${name}"]`);
  const menu = () => document.querySelector('[data-dropdown-menu]');
  const key = (name) => document.activeElement.dispatchEvent(new KeyboardEvent('keydown', { key: name, bubbles: true }));
  const open = async (name) => { button(name).click(); await pause(); assert(menu(), `${name} did not open`); };
  const close = async (name) => {
    key('Escape'); await pause();
    assert(!menu(), `${name} did not close`);
    assert(document.activeElement === button(name), `${name} did not restore focus`);
  };
  assert(!document.querySelector('select'), 'Native select remains on the page');
  if (menu()) { key('Escape'); await pause(); }
  button('Version history').focus(); key('ArrowDown'); await pause();
  assert(document.activeElement.getAttribute('role') === 'menuitemradio', 'Keyboard opening did not focus an option');
  assert(document.activeElement.getAttribute('aria-checked') === 'true', 'Selected version was not exposed');
  document.activeElement.click(); await pause();
  assert(!menu(), 'Selecting a version did not close the menu');
  assert(document.activeElement === button('Version history'), 'Selection did not restore focus');
  await open('Help');
  const first = document.activeElement;
  key('ArrowDown'); assert(document.activeElement !== first, 'Arrow navigation did not advance');
  key('Home'); assert(document.activeElement === first, 'Home did not focus the first option');
  key('End'); assert(document.activeElement.textContent.includes('Keyboard shortcuts'), 'End did not focus the last option');
  await close('Help');
  await open('Help');
  key('Tab'); await pause();
  assert(!menu() && document.activeElement !== button('Help'), 'Tab did not leave the menu');
  await open('Account');
  if (!menu().textContent.includes('Appearance')) {
    [...menu().querySelectorAll('button')].find((el) => el.textContent === 'Theme').click(); await pause();
  }
  assert(button('Account').getAttribute('aria-expanded') === 'true', 'Theme closed its parent menu');
  assert(menu().textContent.includes('Appearance'), 'Theme controls were lost');
  const bounds = menu().getBoundingClientRect();
  const paletteHeading = [...menu().querySelectorAll('p')].find(el => el.textContent.trim() === 'Colour palette');
  assert(paletteHeading && paletteHeading.getBoundingClientRect().bottom <= bounds.bottom,
    'Palette list is hidden below the account menu viewport');
  assert(bounds.left >= 0 && bounds.right <= innerWidth && bounds.bottom <= innerHeight, 'Menu escaped the viewport');
  await close('Account');
  return { passed: true, checks: ['no native select', 'keyboard opening and selected state', 'arrows/Home/End', 'Tab leaves menu', 'Escape and focus restoration', 'controlled Help/Account menus', 'theme stays open', 'viewport containment'] };
})()
