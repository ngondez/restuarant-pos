const test = require('node:test');
const assert = require('node:assert/strict');
require('../static/js/cart_core.js');
const Cart = globalThis.CKCart;
const prod = {product_id: 7, name: 'Latte', price_cents: 450};

test('first add creates line and subtotal', () => {
  const cart=[]; Cart.add(cart,prod,1,10);
  assert.equal(cart.length,1); assert.equal(cart[0].qty,1); assert.equal(Cart.subtotalCents(cart),450);
});
test('adding same product merges quantity; different product remains separate', () => {
  const cart=[]; Cart.add(cart,prod,1,10); Cart.add(cart,prod,2,10);
  Cart.add(cart,{product_id:8,name:'Tea',price_cents:200},1,10);
  assert.equal(cart.length,2); assert.equal(cart[0].qty,3); assert.equal(Cart.subtotalCents(cart),1550);
});
test('quantity change increments/decrements, and zero removes line', () => {
  const cart=[]; Cart.add(cart,prod,2,10); Cart.changeQty(cart,7,1,10); assert.equal(cart[0].qty,3);
  Cart.changeQty(cart,7,-2,10); assert.equal(cart[0].qty,1); Cart.changeQty(cart,7,-1,10); assert.equal(cart.length,0);
});
test('cart entry works even when stock is zero or below requested quantity', () => {
  const cart=[]; Cart.add(cart,prod,2,0); assert.equal(cart[0].qty,2); assert.equal(cart[0].available,0);
  Cart.add(cart,prod,2,3); assert.equal(cart[0].qty,4);
  Cart.changeQty(cart,7,2,3); assert.equal(cart[0].qty,6);
});
test('remove targets correct product id; totals recompute', () => {
  const cart=[]; Cart.add(cart,prod,2,10); Cart.add(cart,{product_id:8,name:'Tea',price_cents:200},3,10);
  Cart.remove(cart,7); assert.equal(cart.length,1); assert.equal(cart[0].product_id,8); assert.equal(Cart.subtotalCents(cart),600);
});
test('invalid quantities rejected', () => { const cart=[]; assert.throws(()=>Cart.add(cart,prod,0,10)); assert.throws(()=>Cart.add(cart,prod,-1,10)); });
