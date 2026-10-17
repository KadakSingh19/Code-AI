const Doctor = require("../models/Doctor");
const bcrypt = require("bcrypt");
const jwt = require("jsonwebtoken");

// Register Doctor
const registerDoctor = async (req, res) => {
    try {
        const { hospitalName, doctorName, email, password } = req.body;

        // Check if email exists
        const doctor = await Doctor.findOne({ email });

        if (doctor) {
            return res.status(400).json({
                message: "Doctor already exists"
            });
        }

        // Hash Password
        const salt = await bcrypt.genSalt(10);
        const hashedPassword = await bcrypt.hash(password, salt);

        // Create Doctor
        const newDoctor = await Doctor.create({
            hospitalName,
            doctorName,
            email,
            password: hashedPassword
        });

        res.status(201).json({
            message: "Doctor Registered Successfully",
            doctor: {
                id: newDoctor._id,
                doctorName: newDoctor.doctorName,
                email: newDoctor.email
            }
        });

    } catch (err) {
        res.status(500).json({
            message: err.message
        });
    }
};

// Login Doctor
const loginDoctor = async (req, res) => {
    try {

        const { email, password } = req.body;

        const doctor = await Doctor.findOne({ email });

        if (!doctor) {
            return res.status(404).json({
                message: "Doctor not found"
            });
        }

        const isMatch = await bcrypt.compare(password, doctor.password);

        if (!isMatch) {
            return res.status(401).json({
                message: "Invalid Credentials"
            });
        }

        const token = jwt.sign(
            {
                id: doctor._id
            },
            process.env.JWT_SECRET,
            {
                expiresIn: "1d"
            }
        );

        res.status(200).json({
            message: "Login Successful",
            token
        });

    } catch (err) {
        res.status(500).json({
            message: err.message
        });
    }
};

module.exports = {
    registerDoctor,
    loginDoctor
};