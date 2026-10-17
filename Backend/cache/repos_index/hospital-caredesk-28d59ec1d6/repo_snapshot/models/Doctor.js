const mongoose = require("mongoose");

const doctorSchema = new mongoose.Schema({
    hospitalName: {
        type: String,
        required: true,
    },
    doctorName: {
        type: String,
        required: true,
    },
    email: {
        type: String,
        required: true,
        unique: true,
    },
    password: {
        type: String,
        required: true,
    },
}, {
    timestamps: true,
});

module.exports = mongoose.model("Doctor", doctorSchema);