import { Router } from "express";
import { prisma } from "../lib/prisma";
import { requireUser } from "../middleware/requireUser";

export const router = Router();

router.get("/invoices", requireUser, async (req, res) => {
  const invoices = await prisma.invoice.findMany({
    where: { accountId: req.user.accountId },
  });
  res.json(invoices);
});
