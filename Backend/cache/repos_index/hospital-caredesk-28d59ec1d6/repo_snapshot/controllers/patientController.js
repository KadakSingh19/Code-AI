const Patient = require("../models/Patient");

// Create Patient
const createPatient = async (req, res) => {
    try {

        const { name, phone, age, gender } = req.body;

        // Check if patient already exists for this doctor
        const patient = await Patient.findOne({
            phone,
            doctorId: req.doctor.id
        });

        if (patient) {
            return res.status(200).json({
                message: "Patient already exists",
                patient
            });
        }

        const newPatient = await Patient.create({
            doctorId: req.doctor.id,
            name,
            phone,
            age,
            gender
        });

        res.status(201).json({
            message: "Patient Created Successfully",
            patient: newPatient
        });

    } catch (err) {
        res.status(500).json({
            message: err.message
        });
    }
};

// Get All Patients
const getPatients = async (req, res) => {
    try {

        const search = req.query.search || "";

        const patients = await Patient.find({
            doctorId: req.doctor.id,
            name: {
                $regex: search,
                $options: "i"
            }
        });

        res.status(200).json(patients);

    } catch (err) {
        res.status(500).json({
            message: err.message
        });
    }
};

// Get Single Patient
const getPatientById = async (req, res) => {
    try {

        const patient = await Patient.findOne({
            _id: req.params.id,
            doctorId: req.doctor.id
        });

        if (!patient) {
            return res.status(404).json({
                message: "Patient Not Found"
            });
        }

        res.status(200).json(patient);

    } catch (err) {
        res.status(500).json({
            message: err.message
        });
    }
};

// Update Patient
const updatePatient = async (req, res) => {
    try {

        const updatedPatient = await Patient.findOneAndUpdate(
            {
                _id: req.params.id,
                doctorId: req.doctor.id
            },
            req.body,
            {
                new: true
            }
        );

        if (!updatedPatient) {
            return res.status(404).json({
                message: "Patient Not Found"
            });
        }

        res.status(200).json({
            message: "Patient Updated Successfully",
            patient: updatedPatient
        });

    } catch (err) {
        res.status(500).json({
            message: err.message
        });
    }
};

// Delete Patient
const deletePatient = async (req, res) => {
    try {

        const patient = await Patient.findOneAndDelete({
            _id: req.params.id,
            doctorId: req.doctor.id
        });

        if (!patient) {
            return res.status(404).json({
                message: "Patient Not Found"
            });
        }

        res.status(200).json({
            message: "Patient Deleted Successfully"
        });

    } catch (err) {
        res.status(500).json({
            message: err.message
        });
    }
};

module.exports = {
    createPatient,
    getPatients,
    getPatientById,
    updatePatient,
    deletePatient
};