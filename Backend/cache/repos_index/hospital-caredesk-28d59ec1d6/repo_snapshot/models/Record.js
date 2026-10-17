const mongoose = require("mongoose");

const recordSchema = new mongoose.Schema({
    doctorId: {
        type: mongoose.Schema.Types.ObjectId,
        ref: "Doctor",
        required: true,
    },
    patientId: {
        type: mongoose.Schema.Types.ObjectId,
        ref: "Patient",
        required: true,
    },
    date: {
        type: Date,
        default: Date.now,
    },
    reason: {
        type: String,
        required: true,
    },
    diagnosis: {
        type: String,
    },
    medicines: [
        {
            name: String,
            dosage: String,
            duration: String,
        }
    ],
    notes: {
        type: String,
    },
}, {
    timestamps: true,
});

module.exports = mongoose.model("Record", recordSchema);