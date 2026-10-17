const express = require("express");
const router = express.Router();

const verifyToken = require("../middleware/authMiddleware");

const {
    createRecord,
    getRecords,
   // getRecordById,
    updateRecord,
    deleteRecord
} = require("../controllers/recordController");

router.post("/:patientId", verifyToken, createRecord);

router.get("/:patientId", verifyToken, getRecords);

//router.get("/single/:recordId", verifyToken, getRecordById);

router.put("/:recordId", verifyToken, updateRecord);

router.delete("/:recordId", verifyToken, deleteRecord);

module.exports = router;