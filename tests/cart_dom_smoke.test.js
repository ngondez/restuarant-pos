// Smoke-test the actual POS page's menu click handler with a small DOM mock.
// This is not a browser/E2E test, but it verifies that clicking Add wires into
// the cart state and renders a line through the page's inline POS script.
const test = require('node:test');
const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');
const vm = require('node:vm');

const root = path.resolve(__dirname, '..');
const posHtml = fs.readFileSync(path.join(root, 'templates/pos.html'), 'utf8');
const coreJs = fs.readFileSync(path.join(root, 'static/js/cart_core.js'), 'utf8');
const inlineScript = [...posHtml.matchAll(/<script>([\s\S]*?)<\/script>/g)].map(m => m[1]).at(-1)
  .replaceAll('{{ reward_threshold|default(100) }}', '100')
  .replaceAll('{{ reward_value_cents|default(10000) }}', '10000')
  .replaceAll('{{url_for("pos.hold_order")}}', '/hold_order')
  .replaceAll('{{url_for("pos.open_orders")}}', '/open_orders')
  .replaceAll('{{url_for("pos.checkout")}}', '/checkout');

class El {
  constructor(id='') { this.id=id; this.children=[]; this.listeners={}; this.dataset={}; this.style={}; this.className=''; this.value=''; this.checked=false; this.disabled=false; this.textContent=''; this.options=[]; this.selectedIndex=0; }
  addEventListener(type, fn) { (this.listeners[type] ||= []).push(fn); }
  dispatch(type, event={}) { for (const fn of this.listeners[type]||[]) fn({target:event.target||this, ...event}); }
  append(...nodes) { this.children.push(...nodes); }
  replaceChildren(...nodes) { this.children=nodes; }
  querySelector(selector) { if (selector==='tbody' && this.id==='cartTable') return ids.tbody; if (selector==='.menu-qty' && this.id==='menuCard') return ids.menuQty; return null; }
  querySelectorAll() { return []; }
  closest(selector) { if (selector==='.add-menu-item' && this.className.includes('add-menu-item')) return this; if (selector==='.menu-card' && this.parent) return this.parent; if (selector==='.cart-qty' && this.className.includes('cart-qty')) return this; if (selector==='.cart-step' && this.className.includes('cart-step')) return this; if (selector==='.remove-item' && this.className.includes('remove-item')) return this; return null; }
}
const ids={};
['cartTable','menuGrid','productSearch','subtotal','totalDue','discountRow','discountValue','cartStatus','amount_given','change_due','payment_method','mpesa_ref','mpesa_ref_box','table_number','clearCartBtn','saveHeldBtn','checkoutBtn','showOrdersBtn','switchTableBtn','walkinBtn','openOrders','tbody','menuCard','menuQty','addButton'].forEach(id=>ids[id]=new El(id));
ids.cartTable.querySelector=selector=>selector==='tbody'?ids.tbody:null;
ids.menuQty.value='1'; ids.amount_given.value='0'; ids.payment_method.value='cash';
ids.addButton.className='add-menu-item'; ids.addButton.dataset={productId:'7',name:'Latte',price:'450',available:'0'}; ids.addButton.parent=ids.menuCard; ids.menuCard.querySelector=selector=>selector==='.menu-qty'?ids.menuQty:null;
ids.menuCard.className='menu-card';
const documentMock={
  getElementById(id){return ids[String(id).replace(/^#/, '')]||null;},
  createElement(tag){return new El(tag);}
};
const sandbox={
  document:documentMock, alert:()=>{}, confirm:()=>true, console,
  fetch:async()=>({ok:true,json:async()=>[]}),
  FormData:class {append(){}},
  setTimeout:()=>{}, Promise, Number, Math, JSON,
};
sandbox.window=sandbox;
vm.createContext(sandbox);

// The page uses a single delegated click listener on menuGrid.
vm.runInContext(coreJs, sandbox);
vm.runInContext(inlineScript, sandbox);

test('clicking Add creates a rendered cart line even at zero stock', async () => {
  ids.menuGrid.dispatch('click',{target:ids.addButton});
  assert.equal(ids.tbody.children.length,1);
  let row=ids.tbody.children[0];
  assert.equal(row.children[0].textContent,'Latte');
  assert.equal(Number(row.children[1].children[1].value),1);
  assert.equal(ids.subtotal.textContent,'KSh 4.50');
  assert.equal(ids.totalDue.textContent,'KSh 4.50');

  // Add again should merge, even though available stock is 0.
  ids.menuGrid.dispatch('click',{target:ids.addButton});
  row=ids.tbody.children[0];
  assert.equal(Number(row.children[1].children[1].value),2);
  assert.equal(ids.subtotal.textContent,'KSh 9.00');

  // Manual quantity edit updates the total.
  const qtyInput=row.children[1].children[1]; qtyInput.value='3';
  ids.cartTable.dispatch('change',{target:qtyInput});
  assert.equal(Number(ids.tbody.children[0].children[1].children[1].value),3);
  assert.equal(ids.subtotal.textContent,'KSh 13.50');

  // Remove button clears the line and totals.
  const remove=ids.tbody.children[0].children[4].children[0];
  ids.cartTable.dispatch('click',{target:remove});
  assert.equal(ids.tbody.children.length,0);
  assert.equal(ids.subtotal.textContent,'KSh 0.00');
});
