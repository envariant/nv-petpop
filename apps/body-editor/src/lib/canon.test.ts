import { describe, expect, it } from 'vitest';
import { canon, fmt, shapeKey } from './canon';

describe('canon', () => {
  it('rounds to four places and sorts keys, so tiny drift is the same shape', () => {
    expect(canon({ b: 1.000049, a: [0.12345, 'x'] })).toEqual({ a: [0.1235, 'x'], b: 1 });
    expect(shapeKey({ x: 0.30001, y: { b: 2, a: 1 } })).toBe(shapeKey({ y: { a: 1, b: 2 }, x: 0.3 }));
    expect(shapeKey({ x: 0.3001 })).not.toBe(shapeKey({ x: 0.3 }));
  });
  it('formats a value to its step', () => {
    expect(fmt(0.123456, 0.005)).toBe('0.123');
    expect(fmt(12.4, 1)).toBe('12');
    expect(fmt(0.5, 0.01)).toBe('0.50');
  });
});
