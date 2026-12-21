import React from "react";

type Props = {
  note: string;
};

export function InvoiceNote({ note }: Props) {
  return <p className="invoice-note">{note}</p>;
}
