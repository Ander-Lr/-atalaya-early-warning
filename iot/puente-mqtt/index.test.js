'use strict';

const test = require('node:test');
const assert = require('node:assert/strict');
const { aFila, nodoDelTema } = require('./index');

test('toma el nodo del tema si la trama no lo trae', () => {
  assert.equal(nodoDelTema('ecohack/nodo7/sensores'), 'nodo7');
  assert.equal(aFila('ecohack/nodo7/sensores', { rot_x: 1 }).nodo_id, 'nodo7');
});

test('calcula las mismas alertas que el ESP32', () => {
  const inclinado = aFila('t/n/s', { nodo_id: 'nodo1', rot_x: -26, rot_y: 0 });
  assert.equal(inclinado.alerta_deslizamiento, 1);
  const anegado = aFila('t/n/s', { nodo_id: 'nodo1', suelo_20cm: 81.4, gota_lluvia: 61 });
  assert.deepEqual([anegado.alerta_inundacion, anegado.suelo_20cm], [1, 81]);
  const normal = aFila('t/n/s', { nodo_id: 'nodo1', rot_x: 3, suelo_20cm: 90, gota_lluvia: 10 });
  assert.deepEqual([normal.alerta_deslizamiento, normal.alerta_inundacion], [0, 0]);
});

test('descarta valores que no son numeros y tramas sin nodo', () => {
  const fila = aFila('ecohack/nodo1/sensores', { rot_x: 'abc', temperatura: 17.5 });
  assert.equal(fila.rot_x, null);
  assert.equal(fila.temperatura, 17.5);
  assert.equal(aFila('sin-nodo', {}), null);
});
