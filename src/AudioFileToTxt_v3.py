# -*- coding: utf-8 -*-
"""
Created on Thursday, 6/26/25

@author: Gabriel da Silva
Enhanced by: AI Assistant and Chat GPT
"""

# Imports
from datetime import datetime
import whisper
from pydub import AudioSegment
import subprocess
import os
import re
import tkinter as tk
from tkinter import filedialog, simpledialog, messagebox
from tqdm import tqdm
from dateutil import parser
import shutil
from pathlib import Path


# --- Helper Functions ---
def find_audio_files(directory=None):
    """
    Finds all audio files (MP3) in a given directory or prompts the user to select one.

    Args:
        directory (str, optional): The directory to search. If None, prompts the user.

    Returns:
        list: A list of file paths to MP3 files.
    """
    if directory is None:
        root = tk.Tk()
        root.withdraw()  # Hide the main window
        directory = filedialog.askdirectory(title="Select Directory with Audio Files")
        if not directory: # if user closes the dialog box without choosing a directory
            print("No directory selected.")
            return []
        print(f"Selected directory: {directory}")

    audio_files = []
    try:
        for filename in os.listdir(directory):
            if filename.lower().endswith(".mp3"):
                audio_files.append(os.path.join(directory, filename))
    except FileNotFoundError:
        print(f"Error: Directory not found: {directory}")
        return []
    except Exception as e:
        print(f"An error occurred while listing files: {e}")
        return []

    print(f"Found {len(audio_files)} MP3 files.")
    return audio_files

def run_ollama_with_prompt(transcript_path):
    """
    Prompts user for Ollama model and input prompt, then runs the model with the transcript.
    Saves the AI output to a .response.txt file.
    """
    root = tk.Tk()
    root.withdraw()

    use_ai = messagebox.askyesno("Run AI Model?", "Would you like to run a local AI model (Ollama) on the transcript?")
    if not use_ai:
        return

    model = simpledialog.askstring("Ollama Model", "Enter the name of the Ollama model to use (e.g., llama3):")
    if not model:
        return

    user_prompt = simpledialog.askstring("AI Prompt", "Enter the prompt to provide to the model:")
    if user_prompt is None:
        return

    try:
        with open(transcript_path, "r", encoding="utf-8") as f:
            transcript_text = f.read()

        full_input = f"{user_prompt.strip()}\n\n{transcript_text.strip()}"
        result = subprocess.run(
            ["ollama", "run", model],
            input=full_input,
            text=True,
            capture_output=True,
            check=True
        )

        response_text = result.stdout
        response_path = transcript_path.with_suffix('.response.txt')
        with open(response_path, "w", encoding="utf-8") as f:
            f.write(response_text)

        print(f"AI response saved to: {response_path}")

    except Exception as e:
        print(f"Error running Ollama: {e}")
        messagebox.showerror("AI Error", f"Failed to run AI model:\n{e}")


def extract_date_from_filename(filename: str) -> dict:
    """
    Attempts to extract and parse a date from the filename using various patterns.
    Assumes a specific format: YYMMMDD... (e.g., 25APR09...)

    Args:
        filename (str): The filename to search within.

    Returns:
        dict: A dictionary containing 'y', 'm', 'd' components.
              Returns default/placeholder values if format doesn't match.
    """
    # Basic check for expected length - adjust if needed
    if len(filename) < 8:
         print(f"Warning: Filename '{filename}' too short for expected date format YYMMMDD.")
         # Provide default values or handle as appropriate
         return {"y": "XX", "m": "XXX", "d": "XX"}

    # Assuming the format is strictly YYMMMDD at the start
    return {"y": filename[0:2],
            "m": filename[2:5].upper(), # Standardize month case
            "d": filename[5:8]}

def process_audio(audio_file_path, old_audio_dest_dir):
    """
    Transcribes audio file using Whisper, dynamically handles file paths,
    extracts date from the filename, saves transcript, and moves the
    original audio file.
    """
    print(f"\nProcessing audio file: {audio_file_path}")
    operation_successful = False # Flag to track success for moving file

    # Extract filename from path
    original_filename = os.path.basename(audio_file_path)

    # --- Date Extraction ---
    extracted_date = extract_date_from_filename(original_filename)
    # Handle potential issues if date extraction failed (returned defaults)
    if "XX" in extracted_date.values():
        print(f"Warning: Could not reliably extract date from {original_filename}. Using fallback naming.")
        # Create a fallback date string, perhaps using current time or a generic label
        timestamp = datetime.now().strftime("%Y%m%d%H%M%S")
        date_formatted = f"unknown_date_{timestamp}"
    else:
        date_formatted = f"{extracted_date['m']}_{extracted_date['d']}_{extracted_date['y']}"


    # --- File Handling and Conversion ---
    base_dir = os.path.dirname(audio_file_path)
    base_filename_no_ext = os.path.splitext(original_filename)[0]

    # Create temporary WAV file path
    wav_filename = f"{base_filename_no_ext}_temp.wav" # Make temp name more explicit
    wav_file_path = os.path.join(base_dir, wav_filename)

    # Load and export audio as WAV
    print(f"Converting '{original_filename}' to WAV...")
    try:
        audio = AudioSegment.from_mp3(audio_file_path)
        audio.export(wav_file_path, format="wav")
        print(f"Conversion complete: {wav_file_path}")
    except Exception as e:
        print(f"Error converting {original_filename} to WAV: {e}")
        # Clean up potential partial WAV file if conversion failed midway
        if os.path.exists(wav_file_path):
             try:
                 os.remove(wav_file_path)
                 print(f"Partial temporary WAV file deleted: {wav_file_path}")
             except OSError as rm_err:
                 print(f"Warning: Could not delete partial temporary WAV file {wav_file_path}: {rm_err}")
        return # Stop processing this file if conversion fails

    # --- Transcription ---
    print("Transcribing audio...")
    transcription = None # Initialize transcription variable
    try:
        # Consider using a smaller/faster model if speed is critical, or larger for accuracy
        # Options: "tiny", "base", "small", "medium", "large"
        model = whisper.load_model("base")
        result = model.transcribe(wav_file_path, fp16=False) # fp16=False for CPU compatibility if needed
        transcription = result["text"]
        print("Transcription complete.")
    except Exception as e:
        print(f"Error during transcription for {original_filename}: {e}")
        # Clean up WAV file even if transcription fails
        try:
            os.remove(wav_file_path)
            print(f"Temporary WAV file deleted: {wav_file_path}")
        except OSError as rm_err:
            print(f"Warning: Could not delete temporary WAV file {wav_file_path}: {rm_err}")
        return # Stop processing this file

    # --- Save Transcript ---
    output_filename_base = f"transcript_{date_formatted}.txt"
    output_path = os.path.join(base_dir, output_filename_base)  

    # Handle potential filename collisions for transcript
    counter = 1
    original_output_path = output_path
    while os.path.exists(output_path):
        output_filename_base = f"transcript_{date_formatted}_{counter}.txt"
        output_path = os.path.join(base_dir, output_filename_base)
        counter += 1
        if counter > 100: # Safety break to prevent infinite loop
             print(f"Error: Too many transcript files with the date {date_formatted}. Aborting save for {original_filename}.")
             # Clean up WAV file
             try:
                 os.remove(wav_file_path)
                 print(f"Temporary WAV file deleted: {wav_file_path}")
             except OSError as rm_err:
                 print(f"Warning: Could not delete temporary WAV file {wav_file_path}: {rm_err}")
             return

    if output_path != original_output_path:
        print(f"Warning: Transcript file '{os.path.basename(original_output_path)}' already exists. Saving as '{os.path.basename(output_path)}'.")

    print(f"Saving transcript to {output_path}...")
    try:
        with open(output_path, "w", encoding="utf-8") as file:
            file.write(transcription)
        print(f"Transcript saved successfully.")
        operation_successful = True # Mark operation as successful *only* after saving transcript
    except Exception as e:
        print(f"Error saving transcript to {output_path}: {e}")
        operation_successful = False # Ensure flag is false if saving fails

    # --- Run Ollama with Transcript ---
    run_ollama_with_prompt(Path(output_path))

    # --- Move Original Audio File (ONLY if transcription and save succeeded) ---
    if operation_successful:
        print(f"Attempting to move processed audio file: {original_filename}")
        try:
            # Ensure the destination directory exists
            os.makedirs(old_audio_dest_dir, exist_ok=True)

            # Construct potential destination path
            dest_audio_path = os.path.join(old_audio_dest_dir, original_filename)
            original_dest_audio_path = dest_audio_path # Keep track for warning message

            # Handle potential filename collisions in the destination directory
            move_counter = 1
            dest_base, dest_ext = os.path.splitext(original_filename)
            while os.path.exists(dest_audio_path):
                new_filename = f"{dest_base}_{move_counter}{dest_ext}"
                dest_audio_path = os.path.join(old_audio_dest_dir, new_filename)
                move_counter += 1
                if move_counter > 100: # Safety break
                    print(f"Error: Too many files with the name '{dest_base}' in destination '{old_audio_dest_dir}'. Skipping move for {original_filename}.")
                    dest_audio_path = None # Signal that move should be skipped
                    break

            if dest_audio_path and dest_audio_path != original_dest_audio_path:
                 print(f"Warning: File '{original_filename}' already exists in destination. Moving as '{os.path.basename(dest_audio_path)}'.")

            # Perform the move if a valid destination path was determined
            if dest_audio_path:
                shutil.move(audio_file_path, dest_audio_path)
                print(f"Successfully moved '{original_filename}' to '{dest_audio_path}'")

        except OSError as e:
            print(f"Error moving file {original_filename} to {old_audio_dest_dir}: {e}")
            print("The original audio file remains in the source directory.")
        except Exception as e: # Catch other potential errors like shutil.Error
            print(f"An unexpected error occurred while moving file {original_filename}: {e}")
            print("The original audio file remains in the source directory.")
    else:
         print(f"Skipping move for {original_filename} due to earlier processing errors.")


    # --- Clean up Temporary WAV File ---
    # This should happen regardless of whether the move succeeded, as long as conversion happened
    try:
        if os.path.exists(wav_file_path):
             os.remove(wav_file_path)
             print(f"Temporary WAV file deleted: {wav_file_path}")
        else:
             # This case might happen if conversion failed very early
             print("No temporary WAV file found to delete (might have failed during conversion).")
    except OSError as e:
        print(f"Warning: Could not delete temporary WAV file {wav_file_path}: {e}")


def main():
    """
    Main function to orchestrate audio processing.
    """
    audio_files = find_audio_files() # Let user select directory inside the function

    if not audio_files:
        print("No audio files found or selected. Exiting.")
        return

    # Ensure the global OLD_AUDIO_DIR is valid before starting
    # (Basic check - doesn't guarantee write permissions)
    print(f"Processed files will be moved to: {OLD_AUDIO_DIR}")
    # Optional: You could add a check here to see if the base directory exists
    # base_old_dir = os.path.dirname(OLD_AUDIO_DIR)
    # if not os.path.isdir(base_old_dir):
    #     print(f"Warning: The parent directory for the 'Old' folder ('{base_old_dir}') does not seem to exist.")
    #     # Decide whether to proceed or exit based on this warning

    # Process files with a progress bar
    processed_count = 0
    for audio_file in tqdm(audio_files, desc="Processing Audio Files", unit="file"):
        try:
            # Pass the destination directory to the processing function
            process_audio(audio_file, OLD_AUDIO_DIR)
            # Note: process_audio now handles its own errors more gracefully,
            # but we keep the outer try-except for truly unexpected crashes.
            # We assume process_audio printed relevant error details if it failed internally.
            # We only increment count conceptually here, actual success determined inside process_audio
            processed_count += 1 # Increment loop counter, not necessarily success counter
        except Exception as e:
            # Catch unexpected errors during the processing of a single file
            print(f"\n--- UNEXPECTED CRITICAL ERROR processing file: {os.path.basename(audio_file)} ---")
            print(f"Error details: {e}")
            print("Attempting to continue with the next file...")
            # Optionally add more detailed logging or traceback here
            import traceback
            traceback.print_exc()
            print("------------------------------------------------------------")


    # Note: The completion message might slightly over-report "processed" count
    # if process_audio failed internally but didn't crash the loop.
    # Refining this would require process_audio to return a success status.
    if processed_count > 0:
         print(f"\nAttempted processing for {processed_count} audio file(s). Check logs above for details on each file.")
    else:
        # This case should only happen if find_audio_files returned a list
        # but the loop itself didn't run (which is unlikely).
        print("\nNo audio files were processed.")


if __name__ == "__main__":
    main()