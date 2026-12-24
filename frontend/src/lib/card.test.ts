import { describe, expect, it } from 'vitest';
import { FORMAT, invalidFields } from './card';

const NOW = new Date('2026-12-18T09:45:00+04:00');
const CARD = { number: '4242 4242 4242 4242', name: 'Nino B', expiry: '12/30', cvc: '123' };

describe('card form', () => {
  it('formats while typing', () => {
    expect(FORMAT.number('42424')).toBe('4242 4');
    expect(FORMAT.number('4242-4242x42424242999')).toBe('4242 4242 4242 4242');
    expect(FORMAT.expiry('12')).toBe('12');
    expect(FORMAT.expiry('123')).toBe('12/3');
    expect(FORMAT.expiry('530')).toBe('05/30');
    // Backspace over the slash does not bring it back.
    expect(FORMAT.expiry('12/')).toBe('12');
    expect(FORMAT.cvc('12a34')).toBe('123');
  });

  it('finds the fields that are not valid', () => {
    expect(invalidFields(CARD, NOW)).toEqual([]);
    expect(invalidFields({ number: '4242', name: '', expiry: '', cvc: '1' }, NOW)).toEqual([
      'number',
      'name',
      'expiry',
      'cvc',
    ]);
    expect(invalidFields({ ...CARD, expiry: '12/26' }, NOW)).toEqual([]); // this month
    expect(invalidFields({ ...CARD, expiry: '11/26' }, NOW)).toEqual(['expiry']);
    expect(invalidFields({ ...CARD, expiry: '13/30' }, NOW)).toEqual(['expiry']);
  });
});
