// SPDX-License-Identifier: EUPL-1.2
#![forbid(unsafe_code)]
use std::{env,fs::File,io::BufReader,process::ExitCode};
fn main()->ExitCode {
    let mut args=env::args_os().skip(1);
    let Some(path)=args.next() else {eprintln!("Usage: strato-model FILE.gguf");return ExitCode::from(2);};
    if args.next().is_some(){eprintln!("Expected one file");return ExitCode::from(2);}
    let result=File::open(path).and_then(|f|{
        if !f.metadata()?.is_file(){return Err(std::io::Error::new(std::io::ErrorKind::InvalidInput,"not a regular file"));}
        strato_model::inspect(BufReader::new(f))
    });
    match result {
        Ok(d)=>{
            println!("GGUF v3 directory only (weights NOT validated)");
            println!("architecture={:?} tensors={} metadata={} alignment={} data_start={} file_size={}",
                d.architecture,d.tensors.len(),d.metadata_count,d.alignment,d.data_start,d.file_size);
            ExitCode::SUCCESS
        },
        Err(e)=>{eprintln!("GGUF inspection failed: {e}");ExitCode::FAILURE}
    }
}
