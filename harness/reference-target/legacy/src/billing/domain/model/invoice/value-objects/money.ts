export class Money {
  constructor(
    readonly amount: number,
    readonly currency: string,
  ) {}

  equals(other: Money): boolean {
    return this.amount === other.amount && this.currency === other.currency;
  }

  add(other: Money): Money {
    return new Money(this.amount + other.amount, this.currency);
  }
}
