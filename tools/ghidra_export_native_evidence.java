/* ###
 * Static evidence exporter for the Progress/OpenEdge native runtime.
 * No target code is executed.
 */
//@category ProgressR

import java.io.BufferedWriter;
import java.io.File;
import java.io.FileWriter;
import java.util.ArrayList;
import java.util.HashMap;
import java.util.HashSet;
import java.util.List;
import java.util.Locale;
import java.util.Map;
import java.util.Set;

import ghidra.app.decompiler.DecompInterface;
import ghidra.app.decompiler.DecompileResults;
import ghidra.app.script.GhidraScript;
import ghidra.program.disassemble.Disassembler;
import ghidra.program.model.address.Address;
import ghidra.program.model.listing.Data;
import ghidra.program.model.listing.Function;
import ghidra.program.model.listing.FunctionIterator;
import ghidra.program.model.listing.Instruction;
import ghidra.program.model.listing.Listing;
import ghidra.program.model.symbol.FlowType;
import ghidra.program.model.mem.Memory;
import ghidra.program.model.mem.MemoryBlock;
import ghidra.program.model.mem.MemoryBlockSourceInfo;

public class ghidra_export_native_evidence extends GhidraScript {
    private static String escape(String value) {
        return value.replace("\\", "\\\\")
            .replace("\"", "\\\"")
            .replace("\r", "\\r")
            .replace("\n", "\\n");
    }

    private static String quote(String value) {
        return "\"" + escape(value == null ? "" : value) + "\"";
    }

    private String addressJson(Address address) {
        long value = address.getOffset();
        long imageBase = currentProgram.getImageBase().getOffset();
        long rva = value - imageBase;
        MemoryBlock block = currentProgram.getMemory().getBlock(address);
        String blockName = block == null ? "" : block.getName();
        long blockOffset = block == null ? -1 : address.subtract(block.getStart());
        String fileOffset = "null";
        if (block != null) {
            for (MemoryBlockSourceInfo sourceInfo : block.getSourceInfos()) {
                if (sourceInfo.contains(address)) {
                    long valueAtFile = sourceInfo.getFileBytesOffset(address);
                    if (valueAtFile >= 0) {
                        fileOffset = Long.toString(valueAtFile);
                        break;
                    }
                }
            }
        }
        return "{\"va\":" + quote(address.toString())
            + ",\"rva\":\""
            + String.format(Locale.ROOT, "0x%08x", rva)
            + "\",\"block\":" + quote(blockName)
            + ",\"block_offset\":" + blockOffset
            + ",\"file_offset\":" + fileOffset
            + "}";
    }

    private static String hex(byte[] bytes) {
        StringBuilder result = new StringBuilder(bytes.length * 2);
        for (byte value : bytes) {
            result.append(String.format(Locale.ROOT, "%02x", value & 0xff));
        }
        return result.toString();
    }

    private static boolean containsAny(String value, List<String> terms) {
        String lower = value.toLowerCase(Locale.ROOT);
        for (String term : terms) {
            if (!term.isEmpty() && lower.contains(term)) {
                return true;
            }
        }
        return false;
    }

    private static boolean isHexAddress(String value) {
        return value.startsWith("0x") || value.matches("[0-9a-fA-F]{6,}");
    }

    private static boolean matchesIgnoreCase(byte[] data, int offset, byte[] needle) {
        for (int index = 0; index < needle.length; index++) {
            int actual = data[offset + index] & 0xff;
            int expected = needle[index] & 0xff;
            if (actual >= 'A' && actual <= 'Z') {
                actual += 'a' - 'A';
            }
            if (expected >= 'A' && expected <= 'Z') {
                expected += 'a' - 'A';
            }
            if (actual != expected) {
                return false;
            }
        }
        return true;
    }

    private static int littleEndianInt(byte[] data, int offset) {
        return (data[offset] & 0xff)
            | ((data[offset + 1] & 0xff) << 8)
            | ((data[offset + 2] & 0xff) << 16)
            | ((data[offset + 3] & 0xff) << 24);
    }

    private static boolean isPrintable(byte value) {
        int unsigned = value & 0xff;
        return unsigned >= 0x20 && unsigned <= 0x7e;
    }

    private static int printableStart(byte[] data, int offset) {
        int start = offset;
        while (start > 0 && isPrintable(data[start - 1])) {
            start--;
        }
        return start;
    }

    private static String asciiContext(byte[] data, int offset) throws Exception {
        int start = printableStart(data, offset);
        int end = offset;
        while (end < data.length && isPrintable(data[end]) && end - start < 256) {
            end++;
        }
        return new String(data, start, end - start, "US-ASCII");
    }

    private static List<String> arguments(String[] args) {
        List<String> values = new ArrayList<>();
        for (String arg : args) {
            values.add(arg);
        }
        return values;
    }

    private String instructionJson(Instruction instruction) throws Exception {
        Address address = instruction.getAddress();
        FlowType flow = instruction.getFlowType();
        return "{\"address\":"
            + quote(address.toString())
            + ",\"text\":" + quote(instruction.toString())
            + ",\"mnemonic\":" + quote(instruction.getMnemonicString())
            + ",\"bytes_hex\":" + quote(hex(instruction.getBytes()))
            + ",\"length\":" + instruction.getLength()
            + ",\"flow\":" + quote(flow == null ? "" : flow.toString())
            + "}";
    }

    private String decompileFunction(Function function) {
        DecompInterface decompiler = new DecompInterface();
        try {
            if (!decompiler.openProgram(currentProgram)) {
                return "";
            }
            DecompileResults results = decompiler.decompileFunction(function, 60, monitor);
            if (results == null || results.getDecompiledFunction() == null) {
                return "";
            }
            return results.getDecompiledFunction().getC();
        }
        finally {
            decompiler.dispose();
        }
    }

    private List<String> rawStringJson(List<String> terms) throws Exception {
        List<String> matches = new ArrayList<>();
        Memory memory = currentProgram.getMemory();
        for (MemoryBlock block : memory.getBlocks()) {
            if (!block.isInitialized() || block.getSize() > Integer.MAX_VALUE) {
                continue;
            }
            byte[] bytes = new byte[(int) block.getSize()];
            memory.getBytes(block.getStart(), bytes);
            for (String term : terms) {
                byte[] needle = term.getBytes("US-ASCII");
                if (needle.length == 0 || needle.length > bytes.length) {
                    continue;
                }
                for (int offset = 0; offset <= bytes.length - needle.length; offset++) {
                    if (matchesIgnoreCase(bytes, offset, needle)) {
                        matches.add("{\"address\":"
                            + quote(block.getStart().add(offset).toString())
                            + ",\"address_location\":"
                            + addressJson(block.getStart().add(offset))
                            + ",\"string_start\":"
                            + quote(block.getStart().add(printableStart(bytes, offset)).toString())
                            + ",\"string_start_location\":"
                            + addressJson(block.getStart().add(printableStart(bytes, offset)))
                            + ",\"term\":" + quote(term)
                            + ",\"value\":" + quote(asciiContext(bytes, offset)) + "}");
                        if (matches.size() >= 1000) {
                            return matches;
                        }
                    }
                }
            }
        }
        return matches;
    }

    private Map<Integer, Address> rawStringAddresses(List<String> terms) throws Exception {
        Map<Integer, Address> addresses = new HashMap<>();
        Memory memory = currentProgram.getMemory();
        for (MemoryBlock block : memory.getBlocks()) {
            if (!block.isInitialized() || block.getSize() > Integer.MAX_VALUE) {
                continue;
            }
            byte[] bytes = new byte[(int) block.getSize()];
            memory.getBytes(block.getStart(), bytes);
            for (String term : terms) {
                byte[] needle = term.getBytes("US-ASCII");
                if (needle.length == 0 || needle.length > bytes.length) {
                    continue;
                }
                for (int offset = 0; offset <= bytes.length - needle.length; offset++) {
                    if (matchesIgnoreCase(bytes, offset, needle)) {
                        Address address = block.getStart().add(printableStart(bytes, offset));
                        addresses.put((int) address.getOffset(), address);
                    }
                }
            }
        }
        return addresses;
    }

    private List<String> rawXrefJson(List<String> terms) throws Exception {
        List<String> matches = new ArrayList<>();
        Map<Integer, Address> targets = rawStringAddresses(terms);
        Set<Integer> targetValues = new HashSet<>(targets.keySet());
        Memory memory = currentProgram.getMemory();
        for (MemoryBlock block : memory.getBlocks()) {
            if (!block.isInitialized() || !block.isExecute() || block.getSize() > Integer.MAX_VALUE) {
                continue;
            }
            byte[] bytes = new byte[(int) block.getSize()];
            memory.getBytes(block.getStart(), bytes);
            // Raw 32-bit matches are candidates only; they are not typed references.
            for (int offset = 0; offset <= bytes.length - 4; offset++) {
                int value = littleEndianInt(bytes, offset);
                if (!targetValues.contains(value)) {
                    continue;
                }
                int contextStart = Math.max(0, offset - 8);
                int contextEnd = Math.min(bytes.length, offset + 12);
                byte[] context = new byte[contextEnd - contextStart];
                System.arraycopy(bytes, contextStart, context, 0, context.length);
                matches.add("{\"address\":"
                    + quote(block.getStart().add(offset).toString())
                    + ",\"address_location\":"
                    + addressJson(block.getStart().add(offset))
                    + ",\"target\":" + quote(targets.get(value).toString())
                    + ",\"target_location\":" + addressJson(targets.get(value))
                    + ",\"instruction\":"
                    + instructionContainingJson(block.getStart().add(offset))
                    + ",\"bytes_hex\":" + quote(hex(context)) + "}");
                if (matches.size() >= 2000) {
                    return matches;
                }
            }
        }
        return matches;
    }

    private Map<Integer, Address> rawPointerTargets(List<String> terms) throws Exception {
        Map<Integer, Address> targets = rawStringAddresses(terms);
        Set<Integer> targetValues = new HashSet<>(targets.keySet());
        Map<Integer, Address> pointers = new HashMap<>();
        Memory memory = currentProgram.getMemory();
        for (MemoryBlock block : memory.getBlocks()) {
            if (!block.isInitialized() || block.getSize() > Integer.MAX_VALUE) {
                continue;
            }
            byte[] bytes = new byte[(int) block.getSize()];
            memory.getBytes(block.getStart(), bytes);
            for (int offset = 0; offset <= bytes.length - 4; offset++) {
                int value = littleEndianInt(bytes, offset);
                if (targetValues.contains(value)) {
                    Address pointer = block.getStart().add(offset);
                    pointers.put((int) pointer.getOffset(), targets.get(value));
                }
            }
        }
        return pointers;
    }

    private List<String> rawPointerXrefJson(List<String> terms) throws Exception {
        List<String> matches = new ArrayList<>();
        Map<Integer, Address> pointers = rawPointerTargets(terms);
        Set<Integer> pointerValues = new HashSet<>(pointers.keySet());
        Memory memory = currentProgram.getMemory();
        for (MemoryBlock block : memory.getBlocks()) {
            if (!block.isInitialized() || !block.isExecute() || block.getSize() > Integer.MAX_VALUE) {
                continue;
            }
            byte[] bytes = new byte[(int) block.getSize()];
            memory.getBytes(block.getStart(), bytes);
            // Pointer-chain matches are candidates only; they are not typed references.
            for (int offset = 0; offset <= bytes.length - 4; offset++) {
                int value = littleEndianInt(bytes, offset);
                if (!pointerValues.contains(value)) {
                    continue;
                }
                int contextStart = Math.max(0, offset - 8);
                int contextEnd = Math.min(bytes.length, offset + 12);
                byte[] context = new byte[contextEnd - contextStart];
                System.arraycopy(bytes, contextStart, context, 0, context.length);
                matches.add("{\"address\":"
                    + quote(block.getStart().add(offset).toString())
                    + ",\"address_location\":"
                    + addressJson(block.getStart().add(offset))
                    + ",\"pointer\":"
                    + quote(String.format(Locale.ROOT, "%08x", value))
                    + ",\"target\":" + quote(pointers.get(value).toString())
                    + ",\"target_location\":" + addressJson(pointers.get(value))
                    + ",\"instruction\":"
                    + instructionContainingJson(block.getStart().add(offset))
                    + ",\"bytes_hex\":" + quote(hex(context)) + "}");
                if (matches.size() >= 2000) {
                    return matches;
                }
            }
        }
        return matches;
    }

    private String instructionContainingJson(Address address) throws Exception {
        Instruction instruction = currentProgram.getListing().getInstructionContaining(address);
        return instruction == null ? "null" : instructionJson(instruction);
    }

    @Override
    public void run() throws Exception {
        List<String> args = arguments(getScriptArgs());
        if (args.size() < 1) {
            throw new IllegalArgumentException("usage: output.json [address] [term1,term2,...]");
        }
        File output = new File(args.get(0));
        boolean hasAddress = args.size() > 1 && isHexAddress(args.get(1));
        String addressText = hasAddress ? args.get(1) : "";
        List<String> terms = new ArrayList<>();
        int termStart = hasAddress ? 2 : 1;
        int instructionLimit = 16;
        if (hasAddress && args.size() > termStart) {
            String countValue = null;
            if (args.get(termStart).equals("count") && args.size() > termStart + 1) {
                countValue = args.get(termStart + 1);
                termStart += 2;
            }
            else if (args.get(termStart).startsWith("count=")) {
                countValue = args.get(termStart).substring("count=".length());
                termStart++;
            }
            if (countValue != null) {
                instructionLimit = Integer.parseInt(countValue);
            }
        }
        if (instructionLimit != 16) {
            if (instructionLimit < 1 || instructionLimit > 256) {
                throw new IllegalArgumentException("count must be between 1 and 256");
            }
        }
        if (args.size() > termStart) {
            for (int index = termStart; index < args.size(); index++) {
                for (String term : args.get(index).split(",")) {
                    terms.add(term.trim().toLowerCase(Locale.ROOT));
                }
            }
        }

        Listing listing = currentProgram.getListing();
        List<String> matchingFunctions = new ArrayList<>();
        FunctionIterator functions = listing.getFunctions(true);
        while (functions.hasNext() && !monitor.isCancelled()) {
            Function function = functions.next();
            String name = function.getName();
            if (containsAny(name, terms)) {
                matchingFunctions.add("{\"name\":" + quote(name)
                    + ",\"entry\":" + quote(function.getEntryPoint().toString())
                    + ",\"size\":" + function.getBody().getNumAddresses()
                    + "}");
            }
        }

        List<String> matchingStrings = new ArrayList<>();
        for (Data data : listing.getDefinedData(true)) {
            if (monitor.isCancelled()) {
                break;
            }
            Object value = data.getValue();
            if (value != null && containsAny(value.toString(), terms)) {
                matchingStrings.add("{\"address\":" + quote(data.getAddress().toString())
                    + ",\"value\":" + quote(value.toString()) + "}");
            }
        }
        List<String> instructions = new ArrayList<>();
        Function targetFunction = null;
        String targetBytesHex = "";
        if (!addressText.isEmpty()) {
            Address requestedAddress = toAddr(addressText);
            byte[] targetBytes = new byte[32];
            currentProgram.getMemory().getBytes(requestedAddress, targetBytes);
            targetBytesHex = hex(targetBytes);
            Instruction instruction = listing.getInstructionAt(requestedAddress);
            if (instruction == null) {
                instruction = listing.getInstructionContaining(requestedAddress);
            }
            if (instruction == null) {
                Disassembler disassembler = Disassembler.getDisassembler(currentProgram, monitor, null);
                disassembler.disassemble(requestedAddress, null);
                instruction = listing.getInstructionAt(requestedAddress);
                if (instruction == null) {
                    instruction = listing.getInstructionContaining(requestedAddress);
                }
            }
            targetFunction = listing.getFunctionContaining(requestedAddress);
            for (int index = 0; instruction != null && index < instructionLimit; index++) {
                instructions.add(instructionJson(instruction));
                instruction = listing.getInstructionAfter(instruction.getAddress());
            }
        }

        List<String> rawStrings = rawStringJson(terms);
        List<String> rawXrefs = rawXrefJson(terms);
        List<String> rawPointerXrefs = rawPointerXrefJson(terms);

        try (BufferedWriter writer = new BufferedWriter(new FileWriter(output))) {
            writer.write("{\n");
            writer.write("  \"program\": " + quote(currentProgram.getName()) + ",\n");
            writer.write("  \"image_base\": " + quote(currentProgram.getImageBase().toString()) + ",\n");
            writer.write("  \"target_function\": ");
            if (targetFunction == null) {
                writer.write("null,\n");
            }
            else {
                writer.write("{\"name\":" + quote(targetFunction.getName())
                    + ",\"entry\":" + quote(targetFunction.getEntryPoint().toString())
                    + ",\"size\":" + targetFunction.getBody().getNumAddresses()
                    + ",\"pseudocode\":" + quote(decompileFunction(targetFunction)) + "},\n");
            }
            writer.write("  \"target_bytes_hex\": " + quote(targetBytesHex) + ",\n");
            writer.write("  \"matching_functions\": [\n");
            writer.write(String.join(",\n", matchingFunctions));
            writer.write("\n  ],\n");
            writer.write("  \"matching_strings\": [\n");
            writer.write(String.join(",\n", matchingStrings));
            writer.write("\n  ],\n");
            writer.write("  \"raw_string_matches\": [\n");
            writer.write(String.join(",\n", rawStrings));
            writer.write("\n  ],\n");
            writer.write("  \"raw_xrefs\": [\n");
            writer.write(String.join(",\n", rawXrefs));
            writer.write("\n  ],\n");
            writer.write("  \"raw_pointer_xrefs\": [\n");
            writer.write(String.join(",\n", rawPointerXrefs));
            writer.write("\n  ],\n");
            writer.write("  \"instructions\": [\n");
            writer.write(String.join(",\n", instructions));
            writer.write("\n  ]\n}\n");
        }
        println("Wrote static evidence to " + output.getAbsolutePath());
    }
}
