/** The card form of the demo payment. Pure text work: nothing here is sent or stored. */
export interface Card {
  number: string;
  name: string;
  expiry: string;
  cvc: string;
}
export type CardField = keyof Card;

export const EMPTY_CARD: Card = { number: '', name: '', expiry: '', cvc: '' };

const digits = (text: string, max: number) => text.replace(/\D/g, '').slice(0, max);

/** What a field shows while the user types. */
export const FORMAT: Record<CardField, (text: string) => string> = {
  /** "4242 4242 4242 4242" */
  number: (text) => digits(text, 16).replace(/(\d{4})(?=\d)/g, '$1 '),
  name: (text) => text.slice(0, 26),
  /** "12/30"; "5" can only be May. */
  expiry: (text) => {
    const raw = digits(text, 4);
    const all = /^[2-9]/.test(raw) ? digits(`0${raw}`, 4) : raw;
    return all.length > 2 ? `${all.slice(0, 2)}/${all.slice(2)}` : all;
  },
  cvc: (text) => digits(text, 3),
};

/** The fields that are not valid yet. Cards are good until the end of their month. */
export function invalidFields(card: Card, now: Date): CardField[] {
  const [month, year] = card.expiry.split('/').map(Number);
  const isExpiryValid =
    /^\d{2}\/\d{2}$/.test(card.expiry) &&
    month >= 1 &&
    month <= 12 &&
    (2000 + year) * 12 + month > now.getFullYear() * 12 + now.getMonth();
  const valid: Record<CardField, boolean> = {
    number: digits(card.number, 16).length === 16,
    name: card.name.trim().length > 1,
    expiry: isExpiryValid,
    cvc: card.cvc.length === 3,
  };
  return (Object.keys(valid) as CardField[]).filter((field) => !valid[field]);
}
