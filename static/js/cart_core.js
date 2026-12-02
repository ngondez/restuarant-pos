/* CK's POS cart core. Pure cart operations: no DOM or network dependencies. */
(function (root) {
  'use strict';
  function clone(cart) { return cart.map(item => ({...item})); }
  function findIndex(cart, productId) { return cart.findIndex(item => Number(item.product_id) === Number(productId)); }
  function add(cart, product, qty, available) {
    qty = Number(qty);
    available = Number(available);
    if (!Number.isFinite(qty) || qty <= 0) throw new Error('Quantity must be greater than zero');
    if (!Number.isFinite(available) || available < 0) throw new Error('Invalid availability');
    const idx = findIndex(cart, product.product_id);
    const current = idx >= 0 ? Number(cart[idx].qty) : 0;
    // Availability is informational in the cart. The server performs strict
    // recipe/ingredient validation during checkout, so a zero-stock item can
    // still be added, held, or edited while inventory is being updated.
    if (idx >= 0) {
      cart[idx].qty = current + qty;
      cart[idx].available = available;
    } else {
      cart.push({...product, available, qty, discount: 0, discount_type: null});
    }
    return cart;
  }
  function changeQty(cart, productId, delta, availableById) {
    const idx = findIndex(cart, productId);
    if (idx < 0) throw new Error('Item is not in cart');
    const next = Number(cart[idx].qty) + Number(delta);
    if (next <= 0) { cart.splice(idx, 1); return cart; }
    // Do not block cart quantity edits on stale client-side stock. Checkout
    // validates current inventory transactionally on the server.
    cart[idx].qty = next;
    return cart;
  }
  function remove(cart, productId) {
    const idx = findIndex(cart, productId);
    if (idx >= 0) cart.splice(idx, 1);
    return cart;
  }
  function subtotalCents(cart) {
    return cart.reduce((sum, item) => sum + Math.round(Number(item.price_cents) * Number(item.qty)), 0);
  }
  root.CKCart = {clone, add, changeQty, remove, subtotalCents};
})(typeof window !== 'undefined' ? window : globalThis);
