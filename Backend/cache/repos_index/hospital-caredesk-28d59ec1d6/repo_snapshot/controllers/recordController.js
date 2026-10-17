const Record = require("../models/Record");
const Patient = require("../models/Patient");

// Create Record
const createRecord = async (req, res) => {
    try {

        const { reason, diagnosis, medicines, notes } = req.body;

        const patient = await Patient.findOne({
            _id: req.params.patientId,
            doctorId: req.doctor.id
        });

        if (!patient) {
            return res.status(404).json({
                message: "Patient not found"
            });
        }

        const record = await Record.create({
            patientId: patient._id,
            doctorId: req.doctor.id,
            reason,
            diagnosis,
            medicines,
            notes
        });

        res.status(201).json({
            message: "Medical Record Added",
            record
        });

    } catch (err) {
        res.status(500).json({
            message: err.message
        });
    }
};

// Get All Records
const getRecords = async (req, res) => {
    try {

        const patient = await Patient.findOne({
            _id: req.params.patientId,
            doctorId: req.doctor.id
        });

        if (!patient) {
            return res.status(404).json({
                message: "Patient not found"
            });
        }

        const records = await Record.find({
            patientId: patient._id,
            doctorId: req.doctor.id
        });

        res.status(200).json(records);

    } catch (err) {
        res.status(500).json({
            message: err.message
        });
    }
};

// Get Single Record
const getRecordById = async (req, res) => {
    try {

        const record = await Record.findOne({
            _id: req.params.recordId,
            doctorId: req.doctor.id
        });

        if (!record) {
            return res.status(404).json({
                message: "Record not found"
            });
        }

        res.status(200).json(record);

    } catch (err) {
        res.status(500).json({
            message: err.message
        });
    }
};

// Update Record
const updateRecord = async (req, res) => {
    try {

        const record = await Record.findOneAndUpdate(
            {
                _id: req.params.recordId,
                doctorId: req.doctor.id
            },
            req.body,
            {
                new: true
            }
        );

        if (!record) {
            return res.status(404).json({
                message: "Record not found"
            });
        }

        res.status(200).json({
            message: "Record Updated Successfully",
            record
        });

    } catch (err) {
        res.status(500).json({
            message: err.message
        });
    }
};

// Delete Record
const deleteRecord = async (req, res) => {
    try {

        const record = await Record.findOneAndDelete({
            _id: req.params.recordId,
            doctorId: req.doctor.id
        });

        if (!record) {
            return res.status(404).json({
                message: "Record not found"
            });
        }

        res.status(200).json({
            message: "Record Deleted Successfully"
        });

    } catch (err) {
        res.status(500).json({
            message: err.message
        });
    }
};

module.exports = {
    createRecord,
    getRecords,
    getRecordById,
    updateRecord,
    deleteRecord
};