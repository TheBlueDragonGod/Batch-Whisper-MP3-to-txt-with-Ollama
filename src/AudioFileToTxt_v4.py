# -*- coding: utf-8 -*-
"""
Created on Thursday, 6/26/25

@author: Gabriel da Silva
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
from time import sleep


# --- Helper Functions ---
# ----------------------------------------------------------------------------------------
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
# ----------------------------------------------------------------------------------------
from time import sleep

def run_ollama_with_prompt(transcript_path):
    """
    Runs Ollama with a predefined prompt from a local file and the given transcript.
    Displays a progress bar while the AI is running.
    Saves the AI output to a .response.txt file.
    """
    try:
        # Get directory of the running script
        script_dir = Path(__file__).parent
        prompt_path = script_dir / "ollama_prompt.txt"

        if not prompt_path.exists():
            print(f"Prompt file not found: {prompt_path}")
            return

        with open(prompt_path, "r", encoding="utf-8") as f:
            user_prompt = f.read().strip()

        with open(transcript_path, "r", encoding="utf-8") as f:
            transcript_text = f.read()

        full_input = f"{user_prompt}\n\n{transcript_text}"

        # Simulated progress bar while AI runs
        print("Running Ollama model...")
        from threading import Thread

        def run_model():
            nonlocal result
            result = subprocess.run(
                ["ollama", "run", "llama3"],
                input=full_input,
                text=True,
                capture_output=True,
                check=True
            )

        result = None
        thread = Thread(target=run_model)
        thread.start()

        with tqdm(total=100, desc="Generating AI Response", bar_format="{l_bar}{bar}| {elapsed}", ncols=75) as pbar:
            while thread.is_alive():
                sleep(0.2)
                pbar.update(1 if pbar.n < 99 else 0)
            pbar.update(100 - pbar.n)

        response_text = result.stdout
        response_path = transcript_path.with_suffix('.response.txt')
        with open(response_path, "w", encoding="utf-8") as f:
            f.write(response_text)

        print(f"AI response saved to: {response_path}")

    except Exception as e:
        print(f"Error running Ollama: {e}")

# ----------------------------------------------------------------------------------------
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

    # File Handling and Conversion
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

    # Transcription
    print("Transcribing audio...")
    transcription = None # Initialize transcription variable
    try:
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

    # Save Transcript
    output_filename_base = f"transcript_{base_filename_no_ext}.txt"
    output_path = os.path.join(base_dir, output_filename_base)  

    # Handle potential filename collisions for transcript
    counter = 1
    original_output_path = output_path
    while os.path.exists(output_path):
        output_filename_base = f"transcript_{base_filename_no_ext}_{counter}.txt"
        output_path = os.path.join(base_dir, output_filename_base)
        counter += 1
        if counter > 100: # Safety break to prevent infinite loop
             print(f"Error: Too many transcript files with the name {base_filename_no_ext}. Aborting save for {original_filename}.")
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

    # Run Ollama with Transcript
    run_ollama_with_prompt(Path(output_path))

    # Move Original Audio File (ONLY if transcription and save succeeded)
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


    # Clean up Temporary WAV File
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
# ----------------------------------------------------------------------------------------
def main():
    """
    Main function to orchestrate audio processing.
    """
    audio_files = find_audio_files() # Let user select directory inside the function

    if not audio_files:
        print("No audio files found or selected. Exiting.")
        return

    root = tk.Tk()
    root.withdraw()
    OLD_AUDIO_DIR = filedialog.askdirectory(title="Select Directory to Move Processed Audio Files")

    if not OLD_AUDIO_DIR:
        print("No destination directory selected. Exiting.")
        return

    print(f"Processed files will be moved to: {OLD_AUDIO_DIR}")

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