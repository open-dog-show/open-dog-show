import { issueInvoiceController } from "../../interfaces/http/controllers/issue-invoice.js";
import { inMemoryInvoices } from "../persistence/inmemory/in-memory-invoice-repository.js";

export const issue = issueInvoiceController(inMemoryInvoices([]));
