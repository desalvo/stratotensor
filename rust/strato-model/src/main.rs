// SPDX-License-Identifier: EUPL-1.2
#![forbid(unsafe_code)]
use std::{env,fs::File,io::BufReader,process::ExitCode};
fn main()->ExitCode {
    let mut args=env::args_os().skip(1);
    let Some(path)=args.next() else {eprintln!("Usage: strato-model FILE.gguf [--validate-weights]");return ExitCode::from(2);};
    let validate=match args.next(){
        None=>false,
        Some(flag) if flag=="--validate-weights"=>true,
        _=>{eprintln!("Unknown option");return ExitCode::from(2);}
    };
    if args.next().is_some(){eprintln!("Unexpected extra argument");return ExitCode::from(2);}
    let result=File::open(path).and_then(|f|{
        if !f.metadata()?.is_file(){return Err(std::io::Error::new(std::io::ErrorKind::InvalidInput,"not a regular file"));}
        let mut reader=BufReader::new(f);
        let d=strato_model::inspect(&mut reader)?;
        let spans=strato_model::validate_spans(&d,u64::MAX)?;
        let mut elements=0u64;
        if validate {
            for i in 0..d.tensors.len(){
                let weights=strato_model::decode::read_decoded(&mut reader,&d,i,512*1024*1024)
                    .map_err(|e|std::io::Error::new(e.kind(),format!("tensor index {i} name={} GGML type={}: {e}",d.tensors[i].name,d.tensors[i].ggml_type)))?;
                elements=elements.checked_add(weights.len() as u64)
                    .ok_or_else(||std::io::Error::new(std::io::ErrorKind::InvalidData,"element count overflow"))?;
            }
        }
        Ok((d,spans,elements))
    });
    match result {
        Ok((d,spans,elements))=>{
            println!("GGUF v3 directory and supported tensor spans validated");
            println!("numerical_scan={} decoded_elements={} (not architecture or inference qualification)",validate,elements);
            println!("architecture={:?} tensors={} metadata={} alignment={} data_start={} file_size={}",
                d.architecture,d.tensors.len(),d.metadata_count,d.alignment,d.data_start,d.file_size);
            println!("validated_spans={} payload_bytes={}",spans.len(),spans.iter().map(|s|s.len).sum::<u64>());
            ExitCode::SUCCESS
        },
        Err(e)=>{eprintln!("GGUF inspection failed: {e}");ExitCode::FAILURE}
    }
}
